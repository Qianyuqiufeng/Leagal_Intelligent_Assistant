"""
自定义类，继承ElasticSearchBM25Retriever
自定义删除索引、索引是否存在判断、创建索引
重写父类的_get_relevant_documents，添加检索返回的数据条数
"""
import hashlib
from typing import List, Optional

from elasticsearch import Elasticsearch
from langchain_community.retrievers import ElasticSearchBM25Retriever
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document

from utils.logger import setup_logger

logger = setup_logger(__name__)


class CustomElasticSearchBM25Retriever(ElasticSearchBM25Retriever):

    # 实例初始化
    def __init__(self, es_url: str, index_name: str, current_size: Optional[int] = None, **kwargs):
        client = Elasticsearch(es_url)

        super().__init__(client=client, index_name=index_name, **kwargs)

        object.__setattr__(self, "index_name", index_name)
        object.__setattr__(self, "current_size", current_size)
        object.__setattr__(self, "client", client)

    # 判断es索引是否存在
    def _check_index_exists(self):
        if self.client.indices.exists(index=self.index_name):
            return True

        return False


    # 删除索引
    def delete_index(self):
        if self._check_index_exists():
            self.client.indices.delete(index=self.index_name)
            logger.info("ES索引删除完成")

    @staticmethod
    def _make_doc_id(doc: Document) -> str:
        """生成 ES 文档 _id:优先用向量索引一致的 _dedup_id;
        没有的话按同样的 source||content 哈希规则计算,
        避免同一个父文档的多个子块共用父 doc_id 而互相覆盖。
        """
        metadata = doc.metadata or {}
        dedup_id = metadata.get("_dedup_id")
        if dedup_id:
            return str(dedup_id)
        raw = f"{metadata.get('source', '')}||{doc.page_content}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    # 添加文档
    def add_documents(self, document: List[Document], **kwargs):
        """将 Langchain Document 添加到 Es 中同时保存元数据"""

        # 构建 Es 文档包含 content和 metadata
        for doc in document:
            es_doc = {
                "content": doc.page_content,
                "metadata": doc.metadata
            }
            # 用子块自己的确定性 ID，而不是继承自父块的 doc_id
            doc_id = self._make_doc_id(doc)
            self.client.index(
                index=self.index_name,
                id=doc_id,
                body=es_doc
            )

        # ES 索引默认近实时刷新，显示 refresh 确保上传后立即能搜到
        self.client.indices.refresh(index=self.index_name)
        logger.info(f"成功存入{len(document)}个索引 到Es")




    # 创建索引,相当于数据库的Table
    def create_index(self, k1=1.5, b=0.75):
        # 先检查索引是否存在
        if self._check_index_exists():
            logger.info(f"索引 [{self.index_name}] 已存在，跳过创建")
            return

        try:
            # 索引的“全局配置”
            settings = {
                "index": {
                    "similarity": {
                        "my_bm25": {
                            "type": "BM25",
                            "k1": k1,
                            "b": b
                        }
                    }
                }
            }
            # 字段的“数据结构定义”
            mappings = {
                "properties": {
                    "content": {
                        "type": "text",
                        "analyzer": "ik_max_word",
                        "search_analyzer": "ik_max_word",
                        "similarity": "my_bm25",
                    },
                    "metadata":{
                        "type": "object",
                        "properties": {
                            "doc_id": {"type": "keyword"},
                            "parent_id": {"type": "keyword"},
                            "doc_type": {"type": "keyword"},
                            "source": {"type": "text", "analyzer": "ik_max_word"},
                            "chunk_id": {"type": "integer"}
                        }
                    }
                }
            }

            # 执行创建索引
            self.client.indices.create(index=self.index_name, settings=settings, mappings=mappings)
            logger.info("ES索引创建成功")

        except Exception as e:
            logger.error("ES索引创建失败")
            raise Exception("ES索引创建失败", e)




    # 继承 LangChain 的检索器（Retriever）基类，并重写（Override）_get_relevant_documents
    # 目的：方法，添加检索返回的数据条数
    def _get_relevant_documents(
            self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> List[Document]:

        # 新增：设置检索返回的数据条数
        size = self.current_size if self.current_size else 10

        # 构建查询字典
        query_dict = {
            "query": {
                "match": {
                    "content": query
                }
            },
            "size": size # 新增：设置检索返回的数据条数
        }

        # 执行查询
        res = self.client.search(
            index=self.index_name,
            body=query_dict
        )

        # 4. 解析结果并包装成Document列表
        document_list = []

        for hit in res["hits"]["hits"]:
            content = hit["_source"]["content"]

            # 获取完整元数据
            metadata = hit["_source"].get("metadata", {})
            # 补充 ES 特有字段
            metadata["score"] = hit["_score"]
            metadata.setdefault("doc_id", hit["_id"])

            doc = Document(page_content=content, metadata=metadata)
            document_list.append(doc)

        return document_list

    # 清除索引文档
    def clear_documents(self):
        response = self.client.delete_by_query(
            index=self.index_name,
            body={
                "query": {
                    "match_all": {}
                }
            },
            refresh=True
        )

        deleted = response.get("deleted", 0)
        logger.info(f"清除掉{deleted}条数据")
