"""
向量检索
根据用户问题检索相关向量，返回给大模型作为上下文
"""
from database.chroma import vectorstore
from utils.config import default_top_k
from utils.logger import setup_logger

logger = setup_logger(__name__)



class VectorRetriever:
    def __init__(
            self,
            vectorstore,
            top_k: int = default_top_k,
            score_threshold: float = 0.5, # 分数阈值
    ):
        self.vectorstore = vectorstore
        self.top_k = top_k
        self.score_threshold = score_threshold


    # similarity_search_with_score:返回分数的相似度检索，返回结果是[(Document, score),(Document, score),...]
    # 根据分数做相对灵活的处理
    def vector_retrieve_with_score(self, query):
        results = self.vectorstore.similarity_search_with_score(
            query,
            k=self.top_k
        )
        # cosine相似度计算：计算出cosine值之后做(1-cosine)，分数越小越相似
        # 判断：分数大于0.5的文档被过滤

        logger.info(f"检索第一个结果：{results[0]}")
        chunks = [(doc, score) for doc, score in results if score <= self.score_threshold]

        logger.info(f"向量检索出{len(chunks)}个文档")

        return chunks

        # 获取相似度的检索器

    def get_retriever(self):
        retriever = vectorstore.as_retriever(
            search_type="similarity_score_threshold",
            search_kwargs={
                "k": self.top_k,
                "score_threshold": self.score_threshold
            }
        )
        return retriever