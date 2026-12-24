"""
bm25索引创建
"""
from typing import List

from langchain_core.documents import Document

from retriever.custom_es_bm25_retriever import CustomElasticSearchBM25Retriever
from utils.config import es_url, es_index_name
from utils.logger import setup_logger

logger = setup_logger(__name__)

class BM25Index:
    """bm25索引创建"""
    def __init__(self, chunks: List[Document], delete_flag: bool= False):
        self.es_retriever = CustomElasticSearchBM25Retriever(
            es_url=es_url,
            index_name=es_index_name
        )
        self.chunks = chunks
        self.delete_flag = delete_flag


    # 添加文档
    def add_documents(self):
        if self.delete_flag:
            self.es_retriever.delete_index()
        # 创建索引
        self.es_retriever.create_index()
        # 添加文档
        self.es_retriever.add_documents(self.chunks)

        logger.info("bm25索引创建完成")

