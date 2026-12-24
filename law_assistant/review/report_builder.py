"""
合同审查报告生成器。

优先使用 python-docx 生成标准 .docx 报告；如果环境未安装 python-docx，
自动回退为 Word 兼容的 HTML .doc 文件，保证 MVP 环境下报告功能可用。
"""
import html
import os
from datetime import datetime

from review.constants import (
    CLAUSE_TYPE_LABELS,
    CONTRACT_TYPE_LABELS,
    RISK_LEVEL_LABELS,
)
from utils.config import review_report_dir
from utils.logger import setup_logger

logger = setup_logger(__name__)


class ReportBuilder:
    """把任务信息和条款审查结果组装为可下载报告。"""

    def build(self, task: dict, clauses: list[dict]) -> str:
        """生成报告文件并返回路径。"""
        os.makedirs(review_report_dir, exist_ok=True)
        # docx 是首选格式，失败时回退到 HTML .doc
        try:
            return self._build_docx(task, clauses)
        except ImportError:
            logger.warning("python-docx 未安装，回退为 Word 兼容 HTML 报告")
            return self._build_html(task, clauses)
        except Exception as error:
            logger.warning("docx报告生成失败，回退为 Word 兼容 HTML 报告: %s", error)
            return self._build_html(task, clauses)

    def _build_docx(self, task: dict, clauses: list[dict]) -> str:
        """使用 python-docx 生成带表格和分级标题的 Word 报告。"""
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt, RGBColor

        document = Document()
        style = document.styles["Normal"]
        style.font.name = "Microsoft YaHei"
        style.font.size = Pt(10.5)

        title = document.add_heading("合同智能审查报告", level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        summary = task.get("summary") or {}
        self._add_info_table(
            document,
            [
                ("合同文件", task.get("file_name", "")),
                ("合同类型", CONTRACT_TYPE_LABELS.get(task.get("contract_type"), task.get("contract_type", ""))),
                ("审查时间", task.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                ("条款数量", str(summary.get("total", len(clauses)))),
                ("综合评分", str(summary.get("score", 0))),
                ("风险等级", RISK_LEVEL_LABELS.get(summary.get("risk_level", "none"), "无风险")),
            ],
        )

        document.add_heading("一、风险分布", level=1)
        distribution = summary.get("risk_counts") or {}
        self._add_info_table(
            document,
            [
                ("高风险", str(distribution.get("high", 0))),
                ("中风险", str(distribution.get("medium", 0))),
                ("低风险", str(distribution.get("low", 0))),
                ("无风险", str(distribution.get("none", 0))),
            ],
        )

        top_risks = summary.get("top_risks") or []
        if top_risks:
            document.add_heading("二、主要风险", level=1)
            for risk in top_risks:
                document.add_paragraph(risk, style="List Bullet")

        document.add_heading("三、条款审查明细", level=1)
        # 只展开有风险的条款，无风险条款不占用报告篇幅
        for clause in clauses:
            level = clause.get("risk_level", "none")
            if level == "none":
                continue
            heading = document.add_heading(level=2)
            run = heading.add_run(
                f"{clause.get('clause_no') or '条款'}  {RISK_LEVEL_LABELS.get(level, level)}"
            )
            run.font.size = Pt(12)
            if level == "high":
                run.font.color.rgb = RGBColor(192, 0, 0)
            elif level == "medium":
                run.font.color.rgb = RGBColor(191, 120, 0)

            self._add_info_table(
                document,
                [
                    ("条款类型", CLAUSE_TYPE_LABELS.get(clause.get("clause_type"), clause.get("clause_type", ""))),
                    ("风险类型", "、".join(clause.get("risk_types") or [])),
                    ("条款标题", clause.get("title", "")),
                ],
            )
            document.add_paragraph("条款原文：")
            document.add_paragraph(clause.get("content", ""))
            document.add_paragraph("风险原因：")
            document.add_paragraph(clause.get("reason") or "无")
            document.add_paragraph("修改建议：")
            document.add_paragraph(clause.get("suggestion") or "无")

            rule_hits = clause.get("rule_hits") or []
            if rule_hits:
                document.add_paragraph("命中规则：")
                for hit in rule_hits:
                    document.add_paragraph(
                        f"{hit.get('name')}（{RISK_LEVEL_LABELS.get(hit.get('severity'), hit.get('severity'))}）：{hit.get('message')}",
                        style="List Bullet",
                    )

            basis = clause.get("legal_basis") or []
            if basis:
                document.add_paragraph("法条依据：")
                for item in basis:
                    document.add_paragraph(
                        f"{item.get('source', '')}：{item.get('snippet', '')}",
                        style="List Bullet",
                    )

        # 低风险条款单独用简表汇总，避免正文过长
        low_clauses = [clause for clause in clauses if clause.get("risk_level") == "low"]
        if low_clauses:
            document.add_heading("四、低风险条款", level=1)
            table = document.add_table(rows=1, cols=3)
            table.style = "Light Grid Accent 1"
            for index, text in enumerate(["条款", "类型", "风险点"]):
                table.rows[0].cells[index].text = text
            for clause in low_clauses:
                row = table.add_row().cells
                row[0].text = clause.get("clause_no") or clause.get("title", "")
                row[1].text = CLAUSE_TYPE_LABELS.get(clause.get("clause_type"), clause.get("clause_type", ""))
                row[2].text = clause.get("reason", "")

        document.add_paragraph()
        note = document.add_paragraph(
            "免责声明：本报告由自动化系统生成，仅作为合同风险识别参考，不构成正式法律意见。重大交易请由执业律师复核。"
        )
        note.runs[0].font.size = Pt(9)
        note.runs[0].font.color.rgb = RGBColor(128, 128, 128)

        path = os.path.join(review_report_dir, f"{task.get('id')}.docx")
        document.save(path)
        return path

    @staticmethod
    def _add_info_table(document, rows: list[tuple[str, str]]):
        """向 Word 文档追加一个两列信息表。"""
        table = document.add_table(rows=0, cols=2)
        table.style = "Light Grid Accent 1"
        for label, value in rows:
            cells = table.add_row().cells
            cells[0].text = label
            cells[1].text = value or ""

    def _build_html(self, task: dict, clauses: list[dict]) -> str:
        """生成 Word 兼容的 HTML 报告，作为 python-docx 缺失时的兜底。"""
        summary = task.get("summary") or {}
        distribution = summary.get("risk_counts") or {}
        rows = []
        for clause in clauses:
            if clause.get("risk_level") == "none":
                continue
            basis = "<br/>".join(
                html.escape(f"{item.get('source', '')}：{item.get('snippet', '')}")
                for item in clause.get("legal_basis") or []
            )
            rows.append(
                "<tr>"
                f"<td>{html.escape(clause.get('clause_no') or '')}</td>"
                f"<td>{html.escape(CLAUSE_TYPE_LABELS.get(clause.get('clause_type'), clause.get('clause_type', '')))}</td>"
                f"<td>{html.escape(RISK_LEVEL_LABELS.get(clause.get('risk_level'), ''))}</td>"
                f"<td>{html.escape('、'.join(clause.get('risk_types') or []))}</td>"
                f"<td>{html.escape(clause.get('content', ''))}</td>"
                f"<td>{html.escape(clause.get('reason', ''))}</td>"
                f"<td>{html.escape(clause.get('suggestion', ''))}</td>"
                f"<td>{basis}</td>"
                "</tr>"
            )

        content = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>合同智能审查报告</title>
<style>
body {{ font-family: "Microsoft YaHei", sans-serif; font-size: 12pt; line-height: 1.7; }}
h1 {{ text-align: center; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #999; padding: 6px; vertical-align: top; }}
th {{ background: #eee; }}
</style></head>
<body>
<h1>合同智能审查报告</h1>
<p>合同文件：{html.escape(task.get('file_name', ''))}</p>
<p>合同类型：{html.escape(CONTRACT_TYPE_LABELS.get(task.get('contract_type'), task.get('contract_type', '')))}</p>
<p>审查时间：{html.escape(str(task.get('created_at') or datetime.now().strftime('%Y-%m-%d %H:%M:%S')))}</p>
<p>综合评分：{summary.get('score', 0)}，条款数量：{summary.get('total', len(clauses))}</p>
<p>风险分布：高风险 {distribution.get('high', 0)}，中风险 {distribution.get('medium', 0)}，低风险 {distribution.get('low', 0)}，无风险 {distribution.get('none', 0)}</p>
<h2>条款审查明细</h2>
<table>
<tr><th>条款</th><th>类型</th><th>风险等级</th><th>风险类型</th><th>原文</th><th>风险原因</th><th>修改建议</th><th>法条依据</th></tr>
{''.join(rows)}
</table>
<p>免责声明：本报告由自动化系统生成，仅作为合同风险识别参考，不构成正式法律意见。</p>
</body>
</html>"""

        path = os.path.join(review_report_dir, f"{task.get('id')}.doc")
        with open(path, "w", encoding="utf-8") as file:
            file.write(content)
        return path
