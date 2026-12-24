"""
意图识别工具：根据用户的问题，通过大模型推理，判断应该调用哪些工具执行检索
"""
import hashlib
from typing import Annotated

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool
from pydantic import BaseModel

from agent.prompt import ANALYZE_PROMPT
from models.llm import strategy_llm
from services.redis_service import RedisService

# 法律聚焦点 LegalFocus 模型定义
class LegalFocus(BaseModel):
    statute_refs: list[str] = []
    case_refs: list[str] = []
    temporal_check: bool = False
    jurisdiction_level: str = ""


class StrategyAnalyzer(BaseModel):
    retrieval_types: list[str]
    need_decomposition: bool
    sub_queries_hint: list[str]
    legal_focus: LegalFocus
    reasoning: str


@tool
def strategy_tool(query: Annotated[str, "用户的问题"]):
    """
    分析用户问题的检索策略。
    由LLM判断需要哪种检索方式（vector/bm25/hybrid/graph），以及是否需要拆分子问题。
    """

    # 引入redis缓存机制，如果用户的问题在缓存中能命中则直接返回缓存中保存的识别结果
    # 如果未命中，则使用大模型进行意图识别，并将识别结果保存到redis缓存中

    # 初始化redis对象
    redis_service = RedisService()

    # 根据用户问题生成redis缓存的key
    cache_key = hashlib.md5(query.strip().lower().encode("utf-8")).hexdigest()
    # 从缓存中获取key对应的value
    cache_result = redis_service.get_strategy(cache_key)

    if cache_result is not None:
        return cache_result

    # 大模型进行意图识别
    prompt_template = ChatPromptTemplate.from_template(ANALYZE_PROMPT)

    chain = prompt_template | strategy_llm.with_structured_output(StrategyAnalyzer)
    # 得到的对象数据类型：StrategyAnalyzer
    result = chain.invoke({"query": query})

    if isinstance(result, StrategyAnalyzer):
        result = result.model_dump()

    # 将大模型识别的结果存入redis缓存
    redis_service.set_strategy(cache_key, result)

    return result
