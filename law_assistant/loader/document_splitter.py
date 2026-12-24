"""
文档分割器
"""
import uuid
from typing import List

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from utils.logger import setup_logger

logger = setup_logger(__name__)


class DocumentSplitter:
    """
    法律文档分割器
    父子文档分割器
    检索时：子文档用于向量匹配 → 通过 parent_id 映射 → 返回父文档给 LLM
    """

    def __init__(self,docs: List[Document],file_name: str):
        self.docs = docs
        self.file_name = file_name


    # 文档分割
    def split(self):
        # 1、对父文档进行分割
        # 父文档分割器
        parent_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1500,
            chunk_overlap=150,
            separators = ["\n\n", "\n", "。", "；", " "],
            keep_separator=True # 保留分隔符
        )

        parent_chunks = parent_splitter.split_documents(self.docs)
        logger.info(f"文档分割完成，共获取{len(parent_chunks)}个父文档")

        filename = self.file_name.split(".")[0] # 获取文件名（不包括后缀）
        # 为每一个父文档分配唯一ID
        parent_docs = [] # 父文档列表
        for chunk in parent_chunks:
            doc_id = str(uuid.uuid4()) # 生成唯一ID
            chunk.metadata["doc_id"] = doc_id       # 往元数据中写入父文档ID
            chunk.metadata["doc_type"] = "parent"   # 往元数据中写入文档类型
            chunk.metadata["source"] = filename  # 往元数据中写入文件名(法律条款来源)

            parent_docs.append(chunk)

        logger.info(f"父文档分割完成，共获取{len(parent_docs)}个父文档")


        # 2、对每一个父文档进行子文档分割
        # 子文档分割器
        child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=512,
            chunk_overlap=50,
            separators=["\n\n", "\n", "。", "；", " "],
            keep_separator=True  # 保留分隔符
        )


        # 对每一个父文档进行子文档分割
        child_docs = []
        for parent in parent_docs:
            parent_id = parent.metadata["doc_id"] # 获取父文档ID
            # 对父文档进行子文档分割
            sub_chunks = child_splitter.split_documents([parent])

            # enumerate: 获取可迭代对象的索引和值，等同于 range(len(sub_chunks))
            for idx, child in enumerate(sub_chunks):
                child.metadata["parent_id"] = parent_id # 给子文档指定对应的父文档ID
                child.metadata["chunk_id"] = idx   # 子文档块序列号，从0开始计数
                child.metadata["doc_type"] = "child"
                child.metadata.pop("doc_id", None)

                # （拓展）复制父文档中有用的元数据，添加给子文档
                USEFUL_META_KEYS = {"source", "title", "author", "publish_date", "category", "version"}
                for k, v in parent.metadata.items():
                    if k in USEFUL_META_KEYS:  # 只复制有用的业务信息
                        child.metadata.setdefault(k, v)

                child_docs.append(child)
                logger.info(f"{parent_id}下{idx}子文档分割完成，共获取{len(child_docs)}个子文档块")

        return parent_docs, child_docs






# 测试
if __name__ == "__main__":
    from document_loader import DocumentLoader

    loader = DocumentLoader("E:\\Haqin_study_Workspace\\Rag\\law_assitant_rag\\law_assistant\\loader\\中华人民共和国刑法_20201226.docx")
    docs = loader.load()
    splitter = DocumentSplitter(docs)
    parent_docs, child_docs = splitter.split()
