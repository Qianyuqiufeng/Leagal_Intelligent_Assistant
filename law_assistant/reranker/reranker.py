"""
创建重排序reranker

"""
import os.path

from langchain_classic.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder


class Reranker:
    def __init__(self):
        # 初始化重排序模型路径（Hugging Face Hub）
        self.model_path = os.path.join(
            os.getenv("HF_HOME"),
            "hub",
            "models--BAAI--bge-reranker-large",
            "snapshots",
            "55611d7bca2a7133960a6d3b71e083071bbfc312"
        )

    # 获取重排序器
    def get_reranker(self):
        cross_encoder = HuggingFaceCrossEncoder(model_name = self.model_path)

        reranker = CrossEncoderReranker(model = cross_encoder,top_n=5)

        return reranker


    def rerank(self, query, docs):
        reranker = self.get_reranker()
        chunks = reranker.compress_documents(docs,query)

        return chunks