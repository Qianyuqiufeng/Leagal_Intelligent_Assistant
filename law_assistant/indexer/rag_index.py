"""
知识库索引创建
    1.向量数据库
    2.BM25索引
    3.图知识库（Neo4j）
"""
from neo4j import Session

from database.chroma import vectorstore
from indexer.bm25_index import BM25Index
from indexer.neo4j_index_chunk import Neo4jIndex

from indexer.vector_index import VectorIndex
from loader.document_loader import DocumentLoader
from loader.document_splitter import DocumentSplitter
from services.parent_doc_service import save_parent_docs


def create_index(
        file_path: str,
        file_name: str,
        db: Session ,
        vector_delete_flag: bool = False,
        bm25_delete_flag: bool = False,
        neo4j_delete_flag: bool = False
):
    # 加载文档
    loader = DocumentLoader(file_path)
    docs = loader.load()

    # 分割文档
    splitter = DocumentSplitter(docs=docs, file_name=file_name)
    parent_chunks,child_chunks = splitter.split()

    # 创建向量数据库索引
    vector_index = VectorIndex(
        chunks=child_chunks,
        vectorstore=vectorstore,
        delete_flag=vector_delete_flag
    )
    vector_index.add_documents()


    # 创建BM25索引
    bm25_index = BM25Index(child_chunks, delete_flag=bm25_delete_flag)
    bm25_index.add_documents()


    # 创建neo4j(图知识库)索引 Todo: 模型带不动暂且不实现
    # neo4j_index = Neo4jIndex(delete_flag = neo4j_delete_flag)
    # neo4j_index.create_neo4j_index(child_chunks)

    # 存储父文档
    save_parent_docs(db = db ,parent_docs=parent_chunks)