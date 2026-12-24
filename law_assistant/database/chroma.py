"""
向量数据库配置
"""
from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings

from utils.config import embeddings_model_name

# 词嵌入模型
embeddings = OllamaEmbeddings(
    model=embeddings_model_name
)

# chroma数据库连接配置
vectorstore = Chroma(
    host="localhost",
    port=8082,
    embedding_function=embeddings,
    collection_name="law_collection", # 默认集合名称(类似于数据库里的表名)
    collection_metadata={"hnsw:space": "cosine"} # HNSW 索引 + 余弦相似度 来做向量检索
)