"""
合同审查业务服务。

负责审查任务的完整生命周期：
1. 创建任务并保存合同文件；
2. 后台执行：解析 -> 切分 -> 规则检查 -> LLM 判定 -> 可选法条检索 -> 汇总 -> 报告；
3. 维护任务状态、阶段、进度和错误信息；
4. 提供任务列表、详情、反馈、报告下载和 SSE 进度流。

后台任务使用独立数据库会话，避免与请求会话生命周期冲突。
"""
import json
import os
import time
import uuid

from review.clause_classifier import classify_clauses
from review.clause_splitter import split_contract
from review.constants import CLAUSE_TYPE_LABELS, CONTRACT_TYPE_LABELS, RISK_LEVEL_WEIGHT
from review.contract_loader import load_contract
from review.legal_basis import LegalBasisService
from review.report_builder import ReportBuilder
from review.risk_judge import RiskJudge
from review.rule_engine import RuleEngine
from database.mysql_db import ReviewClause, ReviewTask, User, init_session
from utils.config import (
    review_batch_size,
    review_enable_legal_basis,
    review_legal_basis_max_clauses,
    review_legal_basis_top_n,
    review_max_clauses,
)
from utils.logger import setup_logger

logger = setup_logger(__name__)


def sse_event(event: str, data) -> str:
    """构造 SSE 事件帧，多行数据统一加 data: 前缀。"""
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False)
    data = "\n".join(f"data: {line}" for line in data.split("\n"))
    return f"event: {event}\n{data}\n\n"


class ReviewService:
    """合同审查任务服务，API 层只负责参数校验和响应封装。"""

    def create_task(
        self,
        db,
        user_id: int,
        file_path: str,
        file_name: str,
        contract_type: str,
        enable_legal_basis: bool | None = None,
    ) -> str:
        """创建审查任务并立即返回 task_id，具体审查由后台任务执行。"""
        task = ReviewTask(
            id=str(uuid.uuid4()),
            user_id=user_id,
            file_name=file_name,
            file_path=file_path,
            contract_type=contract_type,
            status="pending",
            stage="等待审查",
            progress=0,
            enable_legal_basis=review_enable_legal_basis if enable_legal_basis is None else enable_legal_basis,
        )
        db.add(task)
        db.flush()
        task_id = task.id
        db.commit()
        return task_id

    def _update_task(self, db, task: ReviewTask, **fields):
        """批量更新任务字段并提交，供各阶段上报状态和进度。"""
        for key, value in fields.items():
            setattr(task, key, value)
        db.commit()

    def run_review(self, task_id: str):
        """
        后台审查主流程。

        该方法在 FastAPI BackgroundTasks 的线程池中执行，
        因此使用独立 Session，并在 finally 中关闭。
        """
        SessionLocal = init_session()
        db = SessionLocal()
        task = db.query(ReviewTask).filter_by(id=task_id).first()
        if task is None:
            db.close()
            return

        try:
            # 阶段 1：解析合同文件
            self._update_task(
                db,
                task,
                status="parsing",
                stage="解析合同",
                progress=5,
                error_msg=None,
            )
            document = load_contract(task.file_path, task.file_name)

            # 阶段 2：切分条款，并限制最大条款数，避免超长合同拖垮 LLM 调用
            self._update_task(db, task, status="splitting", stage="切分条款", progress=15)
            clauses = split_contract(document)
            if not clauses:
                raise ValueError("未能识别合同条款，请检查文件内容")

            truncated = False
            if len(clauses) > review_max_clauses:
                clauses = clauses[:review_max_clauses]
                truncated = True

            # 阶段 3：规则检查 + 条款分类
            self._update_task(db, task, status="checking", stage="规则检查", progress=25)
            rule_engine = RuleEngine()
            rule_result = rule_engine.evaluate(clauses, task.contract_type)
            clause_types = classify_clauses(clauses)

            # 阶段 4：LLM 批量风险判定，批次完成后回写进度
            self._update_task(db, task, status="judging", stage="智能审查", progress=35)
            judge = RiskJudge(batch_size=review_batch_size)

            def on_judge_progress(done: int, total: int):
                progress = 35 + int(35 * done / max(total, 1))
                self._update_task(db, task, progress=progress)

            llm_results = judge.judge(
                clauses,
                clause_types,
                rule_result["clause_hits"],
                task.contract_type,
                progress_callback=on_judge_progress,
            )

            # 合并规则结果和 LLM 结果，规则命中不会被模型漏判
            merged = []
            for clause in clauses:
                merged.append(
                    judge.merge(
                        clause,
                        clause_types.get(clause.clause_index, "other"),
                        rule_result["clause_hits"].get(clause.clause_index, []),
                        llm_results.get(clause.clause_index),
                    )
                )

            # 合同整体缺失/冲突规则作为一条虚拟条款加入结果
            contract_clause = self._merge_contract_hits(rule_result["contract_hits"])
            if contract_clause:
                merged.append(contract_clause)

            # 阶段 5：可选法条检索，仅对高/中风险条款执行
            if task.enable_legal_basis:
                self._update_task(db, task, stage="检索法条依据", progress=70)
                self._attach_legal_basis(merged, task.contract_type)

            # 阶段 6：汇总评分、风险分布和主要风险
            summary = self._build_summary(merged)
            summary["truncated"] = truncated
            summary["contract_type"] = task.contract_type
            summary["contract_type_label"] = CONTRACT_TYPE_LABELS.get(task.contract_type, task.contract_type)

            # 阶段 7：保存条款结果并生成 Word/HTML 报告
            self._update_task(
                db,
                task,
                status="reporting",
                stage="生成报告",
                progress=90,
                summary_=summary,
            )

            self._replace_clauses(db, task_id, merged)
            report_path = ReportBuilder().build(task.to_dict(), merged)

            # 阶段 8：任务完成
            self._update_task(
                db,
                task,
                status="done",
                stage="审查完成",
                progress=100,
                report_path=report_path,
                summary_=summary,
            )
            logger.info("合同审查完成: %s, 条款 %s 条", task_id, len(merged))
        except Exception as error:
            # 任何阶段失败都要把任务置为 failed，前端才能结束 loading 并展示原因
            logger.error("合同审查失败: %s", error, exc_info=True)
            try:
                self._update_task(
                    db,
                    task,
                    status="failed",
                    stage="审查失败",
                    error_msg=str(error)[:500],
                )
            except Exception:
                db.rollback()
        finally:
            db.close()

    def _merge_contract_hits(self, hits: list[dict]) -> dict | None:
        """把多条合同级缺失规则合并成一条“合同整体”虚拟条款。"""
        if not hits:
            return None

        risk_types = []
        reasons = []
        suggestions = []
        level = "none"
        for hit in hits:
            if hit["risk_type"] not in risk_types:
                risk_types.append(hit["risk_type"])
            if RISK_LEVEL_WEIGHT.get(hit["severity"], 0) > RISK_LEVEL_WEIGHT.get(level, 0):
                level = hit["severity"]
            reasons.append(f"{hit['name']}：{hit['message']}")
            suggestions.append(hit["suggestion"])

        return {
            "clause_index": -1,
            "clause_no": "",
            "clause_type": "other",
            "title": "合同整体",
            "content": "全文检查发现以下缺失或冲突：\n" + "\n".join(reasons),
            "risk_level": level,
            "risk_types": risk_types,
            "reason": "\n".join(reasons),
            "suggestion": "\n".join(dict.fromkeys(suggestions)),
            "rule_hits": hits,
            "legal_basis": [],
        }

    def _attach_legal_basis(self, clauses: list[dict], contract_type: str):
        """为高/中风险条款补充法条依据，限制最多处理条数以控制耗时。"""
        candidates = [
            clause
            for clause in clauses
            if clause.get("risk_level") in {"high", "medium"} and clause.get("clause_index", 0) >= 0
        ][:review_legal_basis_max_clauses]
        if not candidates:
            return

        service = LegalBasisService(top_k=review_legal_basis_top_n)
        for clause in candidates:
            # 用合同类型、条款类型、风险类型和条款标题构造检索 query
            risk_types = "、".join(clause.get("risk_types") or [])
            query = " ".join(
                [
                    CONTRACT_TYPE_LABELS.get(contract_type, ""),
                    CLAUSE_TYPE_LABELS.get(clause.get("clause_type"), ""),
                    risk_types,
                    clause.get("title", ""),
                    (clause.get("reason") or "")[:120],
                ]
            )
            clause["legal_basis"] = service.search(query)

    def _replace_clauses(self, db, task_id: str, clauses: list[dict]):
        """清空任务旧条款结果并批量写入本次审查结果。"""
        db.query(ReviewClause).filter_by(task_id=task_id).delete()
        for clause in clauses:
            db.add(
                ReviewClause(
                    task_id=task_id,
                    clause_index=clause["clause_index"],
                    clause_no=clause.get("clause_no"),
                    clause_type=clause.get("clause_type", "other"),
                    title=clause.get("title", ""),
                    content=clause.get("content", ""),
                    risk_level=clause.get("risk_level", "none"),
                    risk_types=clause.get("risk_types") or [],
                    reason=clause.get("reason", ""),
                    suggestion=clause.get("suggestion", ""),
                    legal_basis=clause.get("legal_basis") or [],
                    rule_hits=clause.get("rule_hits") or [],
                )
            )
        db.commit()

    @staticmethod
    def _build_summary(clauses: list[dict]) -> dict:
        """统计风险分布、综合评分、整体风险等级和主要风险类型。"""
        counts = {"high": 0, "medium": 0, "low": 0, "none": 0}
        risk_type_counter = {}
        for clause in clauses:
            level = clause.get("risk_level", "none")
            counts[level] = counts.get(level, 0) + 1
            if level in {"high", "medium"}:
                for risk_type in clause.get("risk_types") or []:
                    risk_type_counter[risk_type] = risk_type_counter.get(risk_type, 0) + 1

        # 评分规则：高风险扣12分、中风险扣5分、低风险扣1分，最低0分
        score = max(
            0,
            100 - counts["high"] * 12 - counts["medium"] * 5 - counts["low"],
        )
        if counts["high"]:
            risk_level = "high"
        elif counts["medium"]:
            risk_level = "medium"
        elif counts["low"]:
            risk_level = "low"
        else:
            risk_level = "none"

        top_risks = [
            f"{risk_type}（{count}条）"
            for risk_type, count in sorted(
                risk_type_counter.items(),
                key=lambda item: item[1],
                reverse=True,
            )[:5]
        ]

        total = len([clause for clause in clauses if clause.get("clause_index", 0) >= 0])

        return {
            "total": total,
            "risk_counts": counts,
            "score": score,
            "risk_level": risk_level,
            "top_risks": top_risks,
        }

    @staticmethod
    def _can_access(task: ReviewTask, user: User) -> bool:
        """管理员可访问全部任务，普通用户只能访问自己的任务。"""
        return user.username == "admin" or task.user_id == user.id

    def list_tasks(self, db, user: User, page: int = 1, page_size: int = 10) -> dict:
        """分页查询当前用户可见的审查任务。"""
        query = db.query(ReviewTask)
        if user.username != "admin":
            query = query.filter(ReviewTask.user_id == user.id)
        total = query.count()
        tasks = (
            query.order_by(ReviewTask.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": [task.to_dict() for task in tasks],
        }

    def get_task_detail(self, db, task_id: str, user: User) -> dict | None:
        """查询任务详情，附带按条款序号排序的审查结果。"""
        task = db.query(ReviewTask).filter_by(id=task_id).first()
        if task is None:
            return None
        if not self._can_access(task, user):
            raise PermissionError("无权访问该审查任务")

        clauses = (
            db.query(ReviewClause)
            .filter_by(task_id=task_id)
            .order_by(ReviewClause.clause_index.asc())
            .all()
        )
        result = task.to_dict()
        result["clauses"] = [clause.to_dict() for clause in clauses]
        result["contract_type_label"] = CONTRACT_TYPE_LABELS.get(result["contract_type"], result["contract_type"])
        return result

    def update_feedback(self, db, clause_id: int, user: User, action: str, feedback: str = "") -> bool:
        """保存用户对单条审查建议的采纳/忽略反馈。"""
        clause = db.query(ReviewClause).filter_by(id=clause_id).first()
        if clause is None:
            return False
        task = db.query(ReviewTask).filter_by(id=clause.task_id).first()
        if task is None or not self._can_access(task, user):
            raise PermissionError("无权操作该审查结果")
        if action not in {"accepted", "ignored", "pending"}:
            raise ValueError("不支持的反馈状态")
        clause.accepted = action
        clause.feedback = feedback[:500] if feedback else None
        db.commit()
        return True

    def get_report(self, db, task_id: str, user: User) -> tuple[str, str] | None:
        """校验权限和文件存在性后返回 (报告路径, 原合同文件名)。"""
        task = db.query(ReviewTask).filter_by(id=task_id).first()
        if task is None:
            return None
        if not self._can_access(task, user):
            raise PermissionError("无权访问该审查任务")
        if not task.report_path or not os.path.exists(task.report_path):
            return None
        return task.report_path, task.file_name

    def stream_events(self, task_id: str, user):
        """
        SSE 进度流：轮询数据库中的任务状态并推送变化。

        这里不在后台线程和 SSE 之间共享内存队列，
        而是用数据库作为状态源，服务重启或断线重连后仍能拿到最新进度。
        """
        SessionLocal = init_session()
        last_signature = None
        for _ in range(1200):
            db = SessionLocal()
            try:
                task = db.query(ReviewTask).filter_by(id=task_id).first()
                if task is None:
                    yield sse_event("error", {"message": "审查任务不存在"})
                    return
                if not self._can_access(task, user):
                    yield sse_event("error", {"message": "无权访问该审查任务"})
                    return

                # 只在状态/阶段/进度/错误信息变化时推送，减少重复事件
                signature = (task.status, task.stage, task.progress, task.error_msg)
                if signature != last_signature:
                    last_signature = signature
                    yield sse_event(
                        "status",
                        {
                            "task_id": task.id,
                            "status": task.status,
                            "stage": task.stage,
                            "progress": task.progress,
                            "error_msg": task.error_msg,
                            "summary": task.summary_,
                        },
                    )

                if task.status == "done":
                    yield sse_event("done", {"task_id": task.id})
                    return
                if task.status == "failed":
                    yield sse_event("error", {"message": task.error_msg or "审查失败"})
                    return
            finally:
                db.close()
            time.sleep(0.8)

        yield sse_event("error", {"message": "审查超时"})
