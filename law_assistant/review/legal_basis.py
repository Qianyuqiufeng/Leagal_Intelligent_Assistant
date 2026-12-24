"""
法条依据检索服务（可选）。

复用项目现有的 Chroma 向量检索 + Elasticsearch BM25 检索 + RRF 融合，
为高风险/中风险条款补充法条或司法解释片段。
该能力默认关闭，只有前端勾选或配置开启时才执行，避免每条合同都产生额外检索开销。
"""
from utils.logger import setup_logger

logger = setup_logger(__name__)


class LegalBasisService:
    """根据条款风险描述检索相关法条。"""

    def __init__(self, top_k: int = 3):
        self.top_k = top_k

    def search(self, query: str) -> list[dict]:
        """返回 top_k 条法条依据：来源、摘要和融合分数。"""
        if not query.strip():
            return []

        # 延迟导入，避免未开启法条检索时也初始化 Chroma/ES 客户端
        try:
            from database.chroma import vectorstore
            from retriever.custom_es_bm25_retriever import CustomElasticSearchBM25Retriever
            from retriever.hybrid import RrfEnsembleRetriever
            from retriever.vector_retriever import VectorRetriever
            from utils.config import es_index_name, es_url

            # 向量召回负责语义相关，BM25 负责法条编号和关键词精确匹配
            vector_retriever = VectorRetriever(
                vectorstore=vectorstore,
                top_k=10,
                score_threshold=0.6,
            ).get_retriever()
            bm25_retriever = CustomElasticSearchBM25Retriever(
                es_url=es_url,
                index_name=es_index_name,
                current_size=10,
            )
            # 用 RRF 融合两路结果，兼顾语义与关键词命中
            retriever = RrfEnsembleRetriever(
                retrievers=[vector_retriever, bm25_retriever],
                weights=[0.5, 0.5],
            )
            documents = retriever.invoke(query)[: self.top_k]
        except Exception as error:
            logger.warning("法条依据检索失败，跳过: %s", error)
            return []

        # 只返回溯源需要的字段，避免把整段法律原文塞进接口响应
        results = []
        for document in documents:
            metadata = document.metadata or {}
            source = metadata.get("source") or metadata.get("title") or "法律知识库"
            content = (document.page_content or "").strip().replace("\n", " ")
            results.append(
                {
                    "source": source,
                    "snippet": content[:260],
                    "score": metadata.get("rrf_score"),
                }
            )
        return results
