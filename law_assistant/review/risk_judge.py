"""
LLM 风险判定器。

输入是条款原文 + 规则引擎命中结果，由大模型以结构化 JSON 输出：
风险等级、风险类型、风险原因、修改建议。
若结构化输出或模型调用失败，会自动降级为规则引擎结果，保证任务不中断。
"""
import json
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from models.llm import master_llm
from review.clause_splitter import Clause
from review.constants import CONTRACT_TYPE_LABELS, RISK_LEVEL_WEIGHT
from utils.logger import setup_logger

logger = setup_logger(__name__)


# 系统提示词：约束模型的角色、风险等级标准和输出结构
RISK_SYSTEM_PROMPT = """你是一名资深合同审查律师。请根据合同条款原文和规则引擎命中结果，识别条款中的法律与商业风险。

审查要求：
1. 必须对输入的每一个 clause_index 返回一条结果，不得遗漏或新增序号。
2. risk_level 只能取 high、medium、low、none。
3. high：可能导致条款无效、重大责任、权利丧失或重大经济损失。
4. medium：权利义务不对等、约定不明确、存在争议空间。
5. low：表述或流程存在轻微瑕疵，建议优化。
6. none：未发现明显风险。
7. 只依据条款原文和规则命中结果判断，不要编造合同事实、法条编号或案例。
8. reason 用一到三句话说明风险点；suggestion 给出可直接执行的修改建议。
9. 若 risk_level 为 none，reason 与 suggestion 可以为空字符串。

返回 JSON，结构如下：
{{
  "results": [
    {{
      "clause_index": 0,
      "risk_level": "medium",
      "risk_types": ["违约责任"],
      "reason": "风险原因",
      "suggestion": "修改建议"
    }}
  ]
}}"""


# 单条条款的 LLM 判定结果
class ClauseRiskItem(BaseModel):
    clause_index: int
    risk_level: str = Field(default="none")
    risk_types: list[str] = Field(default_factory=list)
    reason: str = ""
    suggestion: str = ""


# 批量判定结果，减少单次请求的调用次数
class ClauseRiskBatch(BaseModel):
    results: list[ClauseRiskItem] = Field(default_factory=list)


LEVEL_ALIASES = {
    "high": "high",
    "高风险": "high",
    "medium": "medium",
    "中风险": "medium",
    "low": "low",
    "低风险": "low",
    "none": "none",
    "无风险": "none",
}


def _normalize_level(level) -> str:
    return LEVEL_ALIASES.get(str(level).strip().lower(), "none")


def _extract_json(text: str) -> dict | None:
    """从模型返回的普通文本中提取 JSON，兼容模型在 JSON 前后加解释。"""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


def _fallback_item(clause: Clause, hits: list[dict]) -> ClauseRiskItem:
    """LLM 不可用时，直接用规则命中结果构造兜底判定。"""
    if not hits:
        return ClauseRiskItem(clause_index=clause.clause_index, risk_level="none")

    risk_types = []
    reasons = []
    suggestions = []
    level = "none"
    for hit in hits:
        if hit["risk_type"] not in risk_types:
            risk_types.append(hit["risk_type"])
        if RISK_LEVEL_WEIGHT.get(hit["severity"], 0) > RISK_LEVEL_WEIGHT.get(level, 0):
            level = hit["severity"]
        reasons.append(hit["message"])
        suggestions.append(hit["suggestion"])

    return ClauseRiskItem(
        clause_index=clause.clause_index,
        risk_level=level,
        risk_types=risk_types,
        reason="；".join(dict.fromkeys(reasons)),
        suggestion="；".join(dict.fromkeys(suggestions)),
    )


class RiskJudge:
    """条款风险判定器：负责组织提示词、调用 LLM、合并规则与模型结果。"""

    def __init__(self, batch_size: int = 5):
        self.batch_size = max(1, batch_size)
        self.prompt = ChatPromptTemplate.from_messages(
            [
                ("system", RISK_SYSTEM_PROMPT),
                ("human", "合同类型：{contract_type}\n\n待审查条款：\n{clauses}\n\n请输出 JSON。"),
            ]
        )

    def _payload(self, clauses: list[Clause], clause_types: dict[int, str], clause_hits: dict[int, list[dict]]) -> list[dict]:
        """构造发给 LLM 的精简条款数据，限制单条长度和规则数量以控制 token。"""
        payload = []
        for clause in clauses:
            hits = clause_hits.get(clause.clause_index, [])
            payload.append(
                {
                    "clause_index": clause.clause_index,
                    "clause_no": clause.clause_no,
                    "clause_type": clause_types.get(clause.clause_index, "other"),
                    "content": clause.content[:1600],
                    "rule_hits": [
                        {
                            "name": hit["name"],
                            "severity": hit["severity"],
                            "message": hit["message"],
                        }
                        for hit in hits[:6]
                    ],
                }
            )
        return payload

    def _invoke(self, contract_type: str, payload: list[dict]) -> ClauseRiskBatch | None:
        """优先使用结构化输出；失败后尝试普通文本 JSON 解析。"""
        clauses_text = json.dumps(payload, ensure_ascii=False, indent=1)
        # 首选 Pydantic 结构化输出，模型直接返回可校验对象
        try:
            chain = self.prompt | master_llm.with_structured_output(ClauseRiskBatch)
            return chain.invoke(
                {
                    "contract_type": CONTRACT_TYPE_LABELS.get(contract_type, contract_type),
                    "clauses": clauses_text,
                }
            )
        except Exception as error:
            logger.warning("结构化风险审查失败，尝试解析文本JSON: %s", error)

        # 兼容不支持结构化输出的模型：退回普通文本并手动解析 JSON
        try:
            chain = self.prompt | master_llm
            response = chain.invoke(
                {
                    "contract_type": CONTRACT_TYPE_LABELS.get(contract_type, contract_type),
                    "clauses": clauses_text,
                }
            )
            content = response.content if isinstance(response.content, str) else ""
            data = _extract_json(content)
            if data:
                return ClauseRiskBatch.model_validate(data)
        except Exception as error:
            logger.error("风险审查LLM调用失败: %s", error)

        return None

    def judge(
        self,
        clauses: list[Clause],
        clause_types: dict[int, str],
        clause_hits: dict[int, list[dict]],
        contract_type: str,
        progress_callback=None,
    ) -> dict[int, dict[str, Any]]:
        results: dict[int, dict[str, Any]] = {}
        total = len(clauses)

        for start in range(0, total, self.batch_size):
            # 分批调用，既控制单次上下文长度，也便于向任务进度回调
            batch = clauses[start:start + self.batch_size]
            payload = self._payload(batch, clause_types, clause_hits)
            parsed = self._invoke(contract_type, payload)
            parsed_map = {}
            if parsed is not None:
                parsed_map = {item.clause_index: item for item in parsed.results}

            # 模型漏返回的条款用规则结果兜底，保证每条都有结果
            for clause in batch:
                item = parsed_map.get(clause.clause_index)
                if item is None:
                    item = _fallback_item(clause, clause_hits.get(clause.clause_index, []))
                results[clause.clause_index] = item.model_dump()

            if progress_callback is not None:
                progress_callback(min(start + len(batch), total), total)

        return results

    @staticmethod
    def merge(
        clause: Clause,
        clause_type: str,
        hits: list[dict],
        llm_result: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """
        合并规则结果与 LLM 结果。

        风险等级取两者更高值，风险类型取并集，原因和建议同时保留，
        确保确定性规则不会被模型漏判。
        """
        fallback = _fallback_item(clause, hits)
        llm_item = llm_result or fallback.model_dump()

        rule_level = _normalize_level(fallback.risk_level)
        llm_level = _normalize_level(llm_item.get("risk_level", "none"))
        final_level = max(
            [rule_level, llm_level],
            key=lambda level: RISK_LEVEL_WEIGHT.get(level, 0),
        )

        risk_types = []
        for item in list(fallback.risk_types) + list(llm_item.get("risk_types", [])):
            if item and item not in risk_types:
                risk_types.append(item)

        reasons = []
        if llm_item.get("reason"):
            reasons.append(llm_item["reason"])
        if fallback.reason:
            reasons.append("规则命中：" + fallback.reason)
        if final_level != "none" and not risk_types:
            risk_types.append("综合风险")

        suggestions = []
        if llm_item.get("suggestion"):
            suggestions.append(llm_item["suggestion"])
        if fallback.suggestion:
            suggestions.append(fallback.suggestion)

        return {
            "clause_index": clause.clause_index,
            "clause_no": clause.clause_no,
            "clause_type": clause_type,
            "title": clause.title,
            "content": clause.content,
            "risk_level": final_level,
            "risk_types": risk_types,
            "reason": "\n".join(reasons),
            "suggestion": "\n".join(dict.fromkeys(suggestions)),
            "rule_hits": hits,
        }
