"""
模型配置
"""
from langchain_openai import ChatOpenAI

from utils.config import strategy_model_name, deepseek_model_name
from utils.config import master_model_name
from utils.config import qwen_api_key, qwen_base_url
from utils.config import deepseek_api_key, deepseek_base_url

# 主模型
master_llm = ChatOpenAI(
    model = master_model_name,
    api_key=qwen_api_key,
    base_url=qwen_base_url,
    temperature=0,
)

# 意图识别(辅助)工具的模型
strategy_llm = ChatOpenAI(
    model=strategy_model_name,
    api_key=qwen_api_key,
    base_url=qwen_base_url,
    temperature=0
)

# neo4j三元组提取模型
deepseek_llm = ChatOpenAI(
    model=deepseek_model_name,
    api_key=deepseek_api_key,
    base_url=deepseek_base_url,
    temperature=0
)

# 本地模型
local_llm = ChatOpenAI(
    model="qwen3:8b",  # 对应你 ollama pull 的模型名
    api_key="ollama",  # Ollama 不需要真实 key，填任意非空字符串即可
    base_url="http://localhost:11434/v1",  # 关键：加上 /v1 后缀
    temperature=0,
)
