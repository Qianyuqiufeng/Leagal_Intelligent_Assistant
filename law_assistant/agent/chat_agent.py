"""
Agent智能体，用于从知识库中检索相关文档
"""
from langchain.agents import create_agent
from langchain.agents.middleware import TodoListMiddleware

from agent.prompt import AGENT_SYSTEM_PROMPT
from models.llm import master_llm
from tools.doc_store import DocStore
from tools.reranker_tool import create_rerank_tool
from tools.retriever_tools import create_retrieve_tools
from tools.strategy_tool import strategy_tool


def build_agent(doc_store: DocStore):
    # 检索工具
    retriever_tools = create_retrieve_tools(doc_store)
    # 重排工具
    reranker_tool = create_rerank_tool(doc_store)

    agent = create_agent(
        master_llm,
        tools=[
            strategy_tool,
            *retriever_tools,
            reranker_tool
        ],
        system_prompt=AGENT_SYSTEM_PROMPT,
        middleware=[TodoListMiddleware()]
    )

    return agent