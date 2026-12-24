"""
合同审查规则引擎。

规则配置来自 rules/contract_rules.json，分为两类：
1. clause 级规则：对单条条款做关键词、正则或数值阈值判断；
2. contract 级规则：检查合同是否缺少争议解决、违约责任等必备条款。

规则结果会作为 LLM 风险判定的先验信息，保证确定性风险不会被模型漏掉。
"""
import json
import os
import re
from typing import Any

from review.clause_classifier import classify_clauses
from review.clause_splitter import Clause


DEFAULT_RULES_PATH = os.path.join(os.path.dirname(__file__), "rules", "contract_rules.json")


def _hit(rule: dict, matched_text: str) -> dict:
    """把规则定义转换为统一的风险命中结构。"""
    return {
        "code": rule["code"],
        "name": rule["name"],
        "risk_type": rule["risk_type"],
        "severity": rule["severity"],
        "message": rule["message"],
        "suggestion": rule["suggestion"],
        "matched_text": matched_text,
    }


def _compare(value: float, operator: str, threshold: float) -> bool:
    """根据规则中的操作符比较数值。"""
    if operator == ">":
        return value > threshold
    if operator == ">=":
        return value >= threshold
    if operator == "<":
        return value < threshold
    if operator == "<=":
        return value <= threshold
    if operator == "==":
        return value == threshold
    return False


class RuleEngine:
    """规则引擎：加载 JSON 规则并对合同条款执行匹配。"""

    def __init__(self, rules_path: str = DEFAULT_RULES_PATH):
        self.rules_path = rules_path
        self.rules = self._load_rules(rules_path)

    @staticmethod
    def _load_rules(path: str) -> list[dict]:
        """读取规则配置文件。"""
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
        return data.get("rules", [])

    @staticmethod
    def _applies(rule: dict, contract_type: str) -> bool:
        """判断规则是否适用于当前合同类型，* 表示所有类型。"""
        types = rule.get("contract_types") or ["*"]
        return "*" in types or contract_type in types

    def evaluate(self, clauses: list[Clause], contract_type: str) -> dict[str, Any]:
        """
        执行全部规则。

        返回：
        - clause_hits: clause_index -> 命中规则列表
        - contract_hits: 合同整体层面的缺失/冲突规则
        - clause_types: clause_index -> 条款分类
        """
        clause_types = classify_clauses(clauses)
        full_text = "\n".join(clause.content for clause in clauses)
        clause_hits: dict[int, list[dict]] = {}
        contract_hits: list[dict] = []

        for rule in self.rules:
            # 先按合同类型过滤，避免劳动合同规则误伤买卖合同
            if not self._applies(rule, contract_type):
                continue

            # contract 级规则检查全文，clause 级规则逐条匹配
            if rule.get("scope") == "contract":
                hit = self._evaluate_contract_rule(rule, clauses, clause_types, full_text)
                if hit:
                    contract_hits.append(hit)
                continue

            for clause in clauses:
                hit = self._evaluate_clause_rule(rule, clause)
                if hit:
                    clause_hits.setdefault(clause.clause_index, []).append(hit)

        return {
            "clause_hits": clause_hits,
            "contract_hits": contract_hits,
            "clause_types": clause_types,
        }

    def _evaluate_clause_rule(self, rule: dict, clause: Clause) -> dict | None:
        """对单条条款执行规则，命中时返回统一的风险结构。"""
        text = clause.content
        match_type = rule.get("match")

        # 关键词规则：命中任意一个关键词即视为命中
        if match_type == "contains_any":
            matched = [pattern for pattern in rule.get("patterns", []) if pattern in text]
            if matched:
                return _hit(rule, "、".join(matched))
            return None

        # 关键词规则：必须同时命中所有关键词，例如“仲裁 + 人民法院”
        if match_type == "contains_all":
            patterns = rule.get("patterns", [])
            if patterns and all(pattern in text for pattern in patterns):
                return _hit(rule, "、".join(patterns))
            return None

        # 正则规则：适合识别固定表述或编号
        if match_type == "regex":
            for pattern in rule.get("patterns", []):
                match = re.search(pattern, text)
                if match:
                    return _hit(rule, match.group(0))
            return None

        # 数值规则：提取比例、天数、月数等数值后与阈值比较
        if match_type == "numeric":
            value_regexes = rule.get("value_regexes") or [rule.get("value_regex", "")]
            values = []
            for value_regex in value_regexes:
                if not value_regex:
                    continue
                values.extend(re.findall(value_regex, text))
            if not values:
                return None
            for raw_value in values:
                if isinstance(raw_value, tuple):
                    raw_value = next((item for item in raw_value if item), "")
                try:
                    value = float(raw_value)
                except (TypeError, ValueError):
                    continue
                if _compare(value, rule.get("operator", ">"), float(rule.get("threshold", 0))):
                    return _hit(rule, f"{raw_value}")

        return None

    def _evaluate_contract_rule(
        self,
        rule: dict,
        clauses: list[Clause],
        clause_types: dict[int, str],
        full_text: str,
    ) -> dict | None:
        """检查合同级缺失规则：既看条款分类，也看全文关键词。"""
        # 如果已有对应类型的条款，则视为该必备条款存在
        required_type = rule.get("required_clause_type", "")
        if required_type and any(clause_type == required_type for clause_type in clause_types.values()):
            return None

        # 条款分类可能不准，再用全文关键词做一次兜底判断
        required_keywords = rule.get("required_keywords", [])
        if any(keyword in full_text for keyword in required_keywords):
            return None

        # 生成合同整体层面的命中结果，后续会作为一条虚拟条款入库
        hit = _hit(rule, rule.get("name", "合同整体"))
        hit["clause_index"] = -1
        hit["clause_no"] = ""
        hit["clause_type"] = "other"
        hit["title"] = "合同整体"
        hit["content"] = "全文检查"
        return hit
