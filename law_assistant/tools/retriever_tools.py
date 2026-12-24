"""
定义检索工具
向量、BM25、图知识库、混合检索
"""
from typing import Dict, Annotated

from langchain_core.documents import Document
from langchain_core.tools import tool
from neo4j import Session

from database.chroma import vectorstore
from database.mysql_db import LegalParentDoc, init_session
from retriever.custom_es_bm25_retriever import CustomElasticSearchBM25Retriever
from retriever.hybrid import RrfEnsembleRetriever
from retriever.neo4j_retriever import Neo4jRetriever
from retriever.vector_retriever import VectorRetriever
from tools.doc_store import DocStore
from utils.config import default_top_k, es_url, es_index_name
from utils.logger import setup_logger
logger = setup_logger()




def create_retrieve_tools(doc_store: DocStore):
    # 工具执行完成过后得到相关文档，将文档进行id映射，统一返回一个字典数据，字典会在工具调用之间共享
    # route：路由，表示哪个工具执行的结果
    # score：检索到的文档得出的分数

    def to_compact(doc: Document, route:str, score: float | None =None):
        # 建立文档和ID的映射关系
        doc_id = doc_store.add_doc(doc)
        # 截取文档的摘要信息
        snippet = doc_store.get_snippet(doc)

        item = {
            "doc_id": doc_id,
            "snippet": snippet,
            "route": route
        }

        if score is not None:
            item["score"] = score

        return item


    # 定义向量检索工具
    @tool
    def vector_retrieve(
            query: Annotated[str, "用户的问题"],
            top_k: Annotated[int, "检索到的文档取前k个"] = default_top_k
    ):
        """
        根据用户问题进行向量数据库检索得到前k个相关的文档片段。当需要单独进行向量检索时调用该工具。
        采用父文档检索模式：向量匹配子文档块后，自动回溯MySQL中的完整父文档返回给大模型。
        """
        # ========== 1. 向量检索（命中子文档块）==========
        retriever = VectorRetriever(
            vectorstore=vectorstore,
            top_k=top_k,
            score_threshold=0.7
        )
        # 进行相似度计算，得到一个列表，其中的元素为元组:(Document, score)
        chunks = retriever.vector_retrieve_with_score(query)

        if not chunks:
            return []

        # ========== 2. 提取去重后的 parent_id，保留最高分 ==========
        # 用 dict 保持插入顺序 + 自动去重，value 存最高相似度分数
        parent_score_map: Dict[str, float] = {}
        for doc, score in chunks:
            parent_id = doc.metadata.get("parent_id")
            if not parent_id:
                logger.warning(f"子文档缺少 parent_id，跳过: {doc.metadata.get('_dedup_id', 'unknown')}")
                continue

            similar_score = 1- score
            # 同一父文档下多个子块命中时，取最高分作为该父文档的相关分数
            if parent_id not in parent_score_map or similar_score > parent_score_map[parent_id]:
                parent_score_map[parent_id] = similar_score


        # ============ 3.从mysql中回查父文档 ================
        parent_ids = list(parent_score_map.keys())

        SessionLocal = init_session()
        with SessionLocal() as db:
            records = (db.query(LegalParentDoc).filter(LegalParentDoc.id.in_(parent_ids)).all())
            parent_record_map = {r.id: r for r in records}

        # =========== 4.按原始文档检索排序组装结果 ==============
        results = []
        for parent_id, best_score in parent_score_map.items():
            record = parent_record_map.get(parent_id)
            if record is None:
                logger.warning(f"父文档未找到，parent_id={parent_id}")
                continue

            # 将 MySQL 记录还原为 Document 对象
            parent_doc = Document(
                page_content=record.content,
                metadata=record.metadata_ or {},
            )
            # 转换为文档id
            result = to_compact(parent_doc, "vector", score=best_score)
            results.append(result)

        logger.info(
            f"向量检索完成: 匹配子块{len(chunks)}个 → "
            f"回溯父文档{len(results)}篇"
        )

        return results



    # 定义bm25检索工具
    @tool
    def bm25_retrieve(
            query: Annotated[str, "用户的问题"],
            top_k: Annotated[int, "检索到的文档取前k个"] = default_top_k
    ):
        """
        根据用户问题进行bm25检索，获取结果中前k个结果的工具。当需要单独进行bm25检索时调用该工具。
        采用父文档检索模式：BM25匹配子文档块后，自动回溯MySQL中的完整父文档返回给大模型。
        """

        # 1.bm25检索(命中子文档块)
        retriever = CustomElasticSearchBM25Retriever(
            es_url=es_url,
            index_name=es_index_name,
            current_size=top_k
        )
        chunks = retriever.invoke(query)

        if not chunks:
            return []

        # 2.提取去重后的 parent_id,保留最高分
        parent_score_map: Dict[str, float] = {}
        for doc in chunks:
            parent_id = doc.metadata.get("parent_id")
            if not parent_id:
                logger.warning(f"子文档缺少 parent_id，跳过: {doc.metadata.get('_dedup_id', 'unknown')}")
                continue

            # 同一父文档下多个子块命中时，取最高 BM25 分数
            score = doc.metadata.get("score")
            if parent_id not in parent_score_map or score > parent_score_map[parent_id]:
                parent_score_map[parent_id] = score


        # 3.从mysql中回查父文档
        parent_ids = list(parent_score_map.keys())
        SessionLocal = init_session()
        with SessionLocal() as db:
            records = (db.query(LegalParentDoc).filter(LegalParentDoc.id.in_(parent_ids)).all())
            parent_record_map = {r.id: r for r in records}

        # 4.按原始文档检索排序组装结果
        results = []

        for parent_id, best_score in parent_score_map.items():
            record = parent_record_map.get(parent_id)
            if record is None:
                logger.warning(f"父文档未找到，parent_id={parent_id}")
                continue

            # 将 MySQL 记录还原为 Document 对象
            parent_doc = Document(
                page_content=record.content,
                metadata=record.metadata_ or {},
            )
            # 转换为文档id
            result = to_compact(parent_doc, "bm25", score=best_score)
            results.append(result)

        logger.info(
            f"BM25检索完成: 匹配子块{len(chunks)}个 → "
            f"回溯父文档{len(results)}篇"
        )
        db.close()
        return results

    # 混合检索工具
    @tool
    def hybrid_retrieve(
            query: Annotated[str, "用户的问题"],
            vector_top_k: Annotated[int, "从向量检索结果中取前k个"] = default_top_k,
            bm25_top_k: Annotated[int, "从BM25检索结果中取前k个"] = default_top_k,
            final_top_k: Annotated[int, "从混合检索最终结果中取前k个"] = default_top_k
    ):
        """
        根据用户的问题进行混合检索，得到 final_top_k 篇完整父文档。
        向量 + BM25 先对子块做 RRF 融合，再按 parent_id 归并（取最高 rrf_score），
        回查 MySQL 得到完整父文档返回，与 vector / bm25 工具保持一致。
        """

        # 初始化向量检索器
        vector_retriever = VectorRetriever(
            vectorstore=vectorstore,
            top_k=vector_top_k,
            score_threshold=0.5
        ).get_retriever()

        # 初始化bm25检索器
        bm25_retriever = CustomElasticSearchBM25Retriever(
            es_url=es_url,
            index_name=es_index_name,
            current_size=bm25_top_k
        )

        # 初始化混合检索器
        hybrid_retriever = RrfEnsembleRetriever(
            retrievers=[vector_retriever, bm25_retriever],
            weights=[0.5, 0.5]
        )

        # 1.RRF 融合：此时拿到的是带 rrf_score 的子块
        chunks = hybrid_retriever.invoke(query)
        if not chunks:
            return []

        # 2.按 parent_id 归并： 同一父文档的多个子块只保留最高 rrf_score
        parent_score_map: Dict[str, float] = {}
        for doc in chunks:
            parent_id = doc.metadata.get("parent_id")
            if not parent_id:
                logger.warning(f"子文档缺少 parent_id，跳过: {doc.metadata.get('_dedup_id', 'unknown')}")
                continue

            score = doc.metadata.get("rrf_score")
            if score is None:
                score = 0.0
            if parent_id not in parent_score_map or score > parent_score_map[parent_id]:
                parent_score_map[parent_id] = score

        if not parent_score_map:
            return []

        # 3.从mysql中回查父文档
        parent_ids = list(parent_score_map.keys())
        SessionLocal = init_session()
        with SessionLocal() as db:
            records = (
                db.query(LegalParentDoc)
                .filter(LegalParentDoc.id.in_(parent_ids))
                .all()
            )
            parent_record_map = {r.id: r for r in records}

        # 4.按融合分数从高到低组装父文档，返回 final_top_k 篇
        ordered = sorted(parent_score_map.items(), key=lambda item: item[1], reverse=True)
        results = []
        for parent_id, best_score in ordered:
            if len(results) >= final_top_k:
                break
            record = parent_record_map.get(parent_id)
            if record is None:
                logger.warning(f"父文档未找到，parent_id={parent_id}")
                continue
            parent_doc = Document(
                page_content=record.content,
                metadata=record.metadata_ or {},
            )
            results.append(to_compact(parent_doc, "hybrid", score=best_score))

        logger.info(
            f"混合检索完成: 融合子块{len(chunks)}个 → "
            f"归并父文档{len(parent_score_map)}个 → 返回{len(results)}篇"
        )

        return results


    # 图知识库检索器
    @tool
    def graph_retrieve(
            query: Annotated[str, "用户的问题"],
            top_k: Annotated[int, "从图知识库检索得到前k个结果"] = default_top_k
    ):
        """
        根据用户问题进行图知识库的检索，获取结果中前k个结果的工具。当需要单独进行图知识库检索时调用该工具。
        """

        retriever = Neo4jRetriever(
            top_k=top_k
        )

        triples = retriever.get_paths(query)

        results = []

        for triple in triples:
            doc = Document(page_content=triple["content"], metadata=triple.get("metadata", {}))
            result = to_compact(doc, "graph")

            results.append(result)

        return results

    return [vector_retrieve, bm25_retrieve, hybrid_retrieve, graph_retrieve]


