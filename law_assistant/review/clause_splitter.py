"""
合同条款切分器。

优先识别“第X条 / 第X章 / 一、 / 1.”等条款编号，将每一条拆成独立 Clause；
若合同没有明显编号，则退化为按段落切分；
过长条款会按句号/分号二次拆分，避免单条内容超出 LLM 上下文。
"""
import re
from dataclasses import dataclass

from review.contract_loader import ContractDocument


# 常见条款编号格式：第X条、第X章/节、阿拉伯数字编号、中文数字编号
ARTICLE_RE = re.compile(
    r"^\s*(第[一二三四五六七八九十百千万零〇两0-9]{1,10}条)\s*[、.．:：]?\s*(.*)$"
)
SECTION_RE = re.compile(
    r"^\s*(第[一二三四五六七八九十百千万零〇两0-9]{1,10}[章节])\s*[、.．:：]?\s*(.*)$"
)
NUMBER_RE = re.compile(r"^\s*(\d{1,3}(?:\.\d{1,3}){0,3})\s*[、.．]\s*(.*)$")
CN_NUMBER_RE = re.compile(r"^\s*([一二三四五六七八九十]{1,3})\s*[、.．]\s*(.*)$")
SENTENCE_BOUNDARY = re.compile(r"(?<=[。；;])")


@dataclass
class Clause:
    """单条合同条款：序号、编号、标题、原文、是否表格。"""

    clause_index: int
    clause_no: str
    title: str
    content: str
    is_table: bool = False


def _clean_title(text: str) -> str:
    """清理标题中的空白和标点，并限制长度。"""
    title = re.sub(r"\s+", " ", text or "").strip(" ：:、.．")
    return title[:60]


def _heading(block: str):
    """判断一个文本块是否是条款标题，返回 (编号, 标题) 或 None。"""
    for pattern in (ARTICLE_RE, SECTION_RE, NUMBER_RE, CN_NUMBER_RE):
        match = pattern.match(block)
        if match:
            return match.group(1), match.group(2).strip()
    return None


def _clause_from_parts(clause_no: str, title: str, parts: list[str], is_table: bool = False) -> Clause:
    """把缓冲区中的多个文本块组装成一条 Clause。"""
    content = "\n".join(part.strip() for part in parts if part.strip()).strip()
    if not title:
        first_line = content.split("\n", 1)[0]
        title = _clean_title(first_line)
    return Clause(0, clause_no, title, content, is_table)


def _flush(buffer: dict, clauses: list[Clause]):
    """把当前缓冲区写入 clauses，过滤过短的噪声块。"""
    if not buffer["parts"]:
        return
    clause = _clause_from_parts(
        buffer["clause_no"],
        buffer["title"],
        buffer["parts"],
        buffer["is_table"],
    )
    if len(clause.content) >= 8 or clause.is_table:
        clauses.append(clause)


def _split_long_clause(clause: Clause) -> list[Clause]:
    """超长条款按句子边界拆分，避免单条文本过长影响 LLM 判定。"""
    if len(clause.content) <= 2500:
        return [clause]

    sentences = [item for item in SENTENCE_BOUNDARY.split(clause.content) if item]
    chunks = []
    current = ""
    for sentence in sentences:
        if current and len(current) + len(sentence) > 1800:
            chunks.append(current)
            current = sentence
        else:
            current += sentence
    if current:
        chunks.append(current)

    result = []
    for index, chunk in enumerate(chunks, start=1):
        result.append(
            Clause(
                clause_index=0,
                clause_no=f"{clause.clause_no}-{index}" if clause.clause_no else "",
                title=f"{clause.title}（{index}）",
                content=chunk,
                is_table=clause.is_table,
            )
        )
    return result


def _fallback_split(blocks: list[str]) -> list[Clause]:
    """无明确条款编号时的兜底切分：长段落独立成条，短段落合并。"""
    clauses = []
    buffer = ""
    for block in blocks:
        # 表格单独作为一条，避免与上下文段落混在一起
        if block.startswith("[表格]"):
            if buffer:
                clauses.append(_clause_from_parts("", "", [buffer]))
                buffer = ""
            clauses.append(_clause_from_parts("", "表格内容", [block], True))
            continue

        # 达到最小长度的段落独立成条；过短的段落先缓存，等待与后续内容合并
        if len(block) >= 12:
            if buffer:
                clauses.append(_clause_from_parts("", "", [buffer]))
                buffer = ""
            clauses.append(_clause_from_parts("", "", [block]))
        else:
            buffer = f"{buffer}\n{block}".strip() if buffer else block
            if len(buffer) >= 500:
                clauses.append(_clause_from_parts("", "", [buffer]))
                buffer = ""

    if buffer:
        clauses.append(_clause_from_parts("", "", [buffer]))

    return clauses


def split_contract(document: ContractDocument) -> list[Clause]:
    """
    合同切分入口。

    先按条款编号聚合文本，再判断是否需要兜底切分，
    最后对超长条款二次拆分并重新编号。
    """
    clauses = []
    buffer = {"clause_no": "", "title": "", "parts": [], "is_table": False}

    for block in document.blocks:
        # 表格不参与条款编号聚合，直接单独成条
        if block.startswith("[表格]"):
            _flush(buffer, clauses)
            buffer = {"clause_no": "", "title": "", "parts": [], "is_table": False}
            clauses.append(_clause_from_parts("", "表格内容", [block], True))
            continue

        # 遇到新的条款标题时，先结束上一条，再开启新条款
        heading = _heading(block)
        if heading:
            _flush(buffer, clauses)
            clause_no, title = heading
            buffer = {
                "clause_no": clause_no,
                "title": _clean_title(title),
                "parts": [block],
                "is_table": False,
            }
        else:
            buffer["parts"].append(block)

    _flush(buffer, clauses)

    # 没有任何条款编号时，退化为按段落切分
    if len(clauses) < 2 or not any(clause.clause_no for clause in clauses):
        clauses = _fallback_split(document.blocks)

    # 超长条款二次拆分后重新生成连续序号
    normalized = []
    for clause in clauses:
        normalized.extend(_split_long_clause(clause))

    for index, clause in enumerate(normalized):
        clause.clause_index = index

    return normalized
