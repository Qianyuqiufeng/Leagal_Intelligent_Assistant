"""
向量数据库索引创建
"""
import hashlib
from typing import List

from langchain_core.documents import Document

from utils.logger import setup_logger

logger = setup_logger(__name__)



class VectorIndex:
    def __init__(self, chunks: List[Document], vectorstore, delete_flag: bool =False):
        self.chunks = chunks
        self.vectorstore = vectorstore
        self.delete_flag = delete_flag

    # 删除向量数据库中的数据
    def delete_vectors(self):
        ids = self.vectorstore.get()["ids"] # 获取向量数据库中所有id
        if len(ids) > 0:
            self.vectorstore.delete(ids=ids)
            logger.info("向量数据库删除完成")


    # 根据文档内容生成确定性ID
    def _generate_doc_id(self, doc: Document) -> str:
        """
        根据文档内容生成确定性ID，用于向量数据库中查询重复数据
        相同内容 -> 相同ID -> upsert时自动覆盖，实现去重
        """

        # 文本内容 + 关键元数据（metadata）生成唯一哈希
        content = doc.page_content
        source = doc.metadata.get("source","") # source 法律来源（如宪法、刑法）
        raw = f"{source}||{content}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]



    # 添加数据到向量数据库
    def add_documents(self):
        if self.delete_flag:
            self.delete_vectors()

        # 去重逻辑：为每个chunk生成确定性ID
        # ChromaDB / Qdrant 等对相同的ID执行upsert，天然去重
        deduplicated_docs = []
        seen_ids = set()
        skipped_count = 0

        for doc in self.chunks:
            doc_id = self._generate_doc_id(doc)

            # 批次内去重：防止同一批chunks中有完全相同的文档
            if doc_id in seen_ids:
                skipped_count += 1
                continue

            seen_ids.add(doc_id)
            # 将确定性ID写入metadata,供后续add_documents使用
            doc.metadata["_dedup_id"] = doc_id
            deduplicated_docs.append(doc)

        if not deduplicated_docs:
            logger.info("所有文档均已存在，无需添加")
            return


        ids = [doc.metadata["_dedup_id"] for doc in deduplicated_docs]

        self.vectorstore.add_documents(
            documents = deduplicated_docs,
            ids=ids,
        )

        logger.info(
            f"向量写入完成: 新增/更新 {len(deduplicated_docs)} 条, "
            f"批次内去重 {skipped_count} 条"
        )