"""
合同文件加载器。

职责：
1. 按文件后缀选择解析方式；
2. docx 使用 zipfile + XML 直接解析，避免额外依赖；
3. pdf/doc 复用项目已有的 MinerU 加载器；
4. txt/md 直接按行读取；
5. 统一返回 ContractDocument（标题 + 文本块列表）供条款切分使用。
"""
import os
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from utils.logger import setup_logger

logger = setup_logger(__name__)

# Word 文档 XML 命名空间和文本节点标签
WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W_T = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"


@dataclass
class ContractDocument:
    """合同解析结果：title 为合同标题，blocks 为按段落/表格拆分的文本块。"""

    title: str
    blocks: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.blocks)


def _read_docx(path: str) -> list[str]:
    """直接解析 docx 内部的 word/document.xml，提取正文段落和表格。"""
    blocks = []
    with zipfile.ZipFile(path) as archive:
        xml_bytes = archive.read("word/document.xml")

    root = ET.fromstring(xml_bytes)
    body = root.find("w:body", WORD_NS)
    if body is None:
        return blocks

    # 只处理 body 的第一层子节点，表格内部的段落交给表格分支统一处理
    for child in body:
        tag = child.tag.split("}")[-1]
        if tag == "p":
            # 一个段落可能由多个 run 组成，需要拼接所有 w:t 文本节点
            text = "".join(node.text or "" for node in child.iter(W_T)).strip()
            if text:
                blocks.append(text)
        elif tag == "tbl":
            # 表格按行拼接，单元格之间用 | 分隔，便于后续条款切分和展示
            rows = []
            for row in child.findall("w:tr", WORD_NS):
                cells = []
                for cell in row.findall("w:tc", WORD_NS):
                    cell_text = "".join(node.text or "" for node in cell.iter(W_T)).strip()
                    cells.append(cell_text)
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                blocks.append("[表格]\n" + "\n".join(rows))

    return blocks


def _read_plain(path: str) -> list[str]:
    """读取 txt/md 文件，按行拆分为文本块。"""
    with open(path, "r", encoding="utf-8", errors="ignore") as file:
        content = file.read()
    return [block.strip() for block in content.replace("\r\n", "\n").split("\n") if block.strip()]


def _read_with_loader(path: str) -> list[str]:
    """pdf/doc 复用项目已有的 MinerU 加载器，再将结果拆成文本块。"""
    from loader.document_loader import DocumentLoader

    docs = DocumentLoader(path).load() or []
    blocks = []
    for doc in docs:
        content = (doc.page_content or "").strip()
        if content:
            blocks.extend([block.strip() for block in content.split("\n") if block.strip()])
    return blocks


def _detect_title(blocks: list[str], file_name: str) -> str:
    """优先使用正文第一行中类似合同/协议的短标题，否则使用文件名。"""
    stem = os.path.splitext(os.path.basename(file_name))[0]
    if blocks:
        first = blocks[0].strip()
        if 2 <= len(first) <= 60 and ("合同" in first or "协议" in first):
            return first
    return stem


def load_contract(path: str, file_name: str) -> ContractDocument:
    """加载合同文件并返回统一的 ContractDocument。"""
    suffix = os.path.splitext(path)[1].lower()
    # docx 走轻量原生解析；pdf/doc 走 MinerU；txt/md 走纯文本读取
    if suffix == ".docx":
        blocks = _read_docx(path)
    elif suffix in {".txt", ".md"}:
        blocks = _read_plain(path)
    elif suffix in {".pdf", ".doc"}:
        blocks = _read_with_loader(path)
    else:
        raise ValueError("暂不支持该合同文件格式")

    blocks = [block for block in blocks if block.strip()]
    if not blocks:
        raise ValueError("合同内容为空或解析失败")

    title = _detect_title(blocks, file_name)
    logger.info("合同解析完成: %s, 文本块 %s 个", file_name, len(blocks))
    return ContractDocument(title=title, blocks=blocks)
