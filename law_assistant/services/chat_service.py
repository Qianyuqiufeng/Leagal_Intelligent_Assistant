"""
Agent RAG 聊天服务。

与classic版本差异：
- 不再是"固定检索管线+LLM回答"，而是由Agent自主编排：策略分析→(拆解)→多路并行
  检索→合并→统一rerank→生成回答
- SSE输出为结构化事件流：strategy / todos / tool_start / tool_end / answer / done
- 每个请求创建独立的DocStore与Agent实例（方案A：doc_id+服务端Store）
"""
import json

from langchain_core.messages import ToolMessage, AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate

from agent.chat_agent import build_agent
from agent.prompt import CONDENSE_QUESTION_PROMPT
from models.llm import strategy_llm
from services.redis_service import RedisService
from tools.doc_store import DocStore
from utils.config import chat_history_max_rounds
from utils.logger import setup_logger

logger = setup_logger(__name__)


def sse_event(event: str, data) -> str:
    """构造SSE格式事件帧"""
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False)
    # 将多行数据按行编码为 data: 前缀，避免内容中的空行（如markdown段落间隔）
    # 破坏SSE帧结构，保证前端能完整解析
    data = "\n".join(f"data: {line}" for line in data.split("\n"))
    return f"event: {event}\n{data}\n\n"


def condense_question(query: str, history: list[dict]) -> str:
    """有会话历史时，把可能带指代的追问改写为可独立检索的问题。"""
    if not history:
        return query

    history_lines = []
    for turn in history:
        history_lines.append(f"用户: {turn.get('user','')}")
        history_lines.append(f"助手: {turn.get('assistant','')[:1500]}")
    try:
        chain = ChatPromptTemplate.from_template(CONDENSE_QUESTION_PROMPT) | strategy_llm
        responses = chain.invoke({
            "history": "\n".join(history_lines),
            "query": query,
        })
        content = responses.content if isinstance(responses.content,str) else ""
        rewritten = content.strip().strip('"').strip("'")
        if rewritten:
            logger.info(f"追问改写: {query} -> {rewritten}")
            return rewritten

    except Exception as error:
        logger.warning(f"追问改写异常,使用原始问题: {error}")
    return query


class AgentChatService:
    # ==================== SSE流式调用 ====================
    async def generator(
            self,
            query: str,
            user_id: int | None = None,
            session_id: str | None = None,
    ):
        """SSE事件流：
        strategy → todos → tool_start/tool_end（可并行多路） → answer(token流) → done
        """
        doc_store = DocStore()
        agent = build_agent(doc_store)

        # =============== 多轮对话：读取会话历史(失败自动降级为单轮) ===============
        redis_service = None
        history = []
        if user_id is not None and session_id:
            try:
                redis_service = RedisService()
                history = redis_service.get_chat_history(user_id, session_id, chat_history_max_rounds)
            except Exception as error:
                logger.warning(f"会话历史读取失败，降级为单轮: {error}")
                redis_service = None

        # 有历史时把追问改写为独立问题；后续策略分析、检索都用这个 query
        agent_query = condense_question(query, history)

        # 构造会话历史消息
        messages = []
        for turn in history:
            messages.append(HumanMessage(content=turn.get("user", "")))
            messages.append(AIMessage(content=turn.get("assistant", "")))
        messages.append(HumanMessage(content=agent_query))

        try:
            # 已看到工具结果消息后，后续AI文本视为最终答案token，实时下发；
            # 此之前的AI文本属于工具调用前的过渡语，不下发
            seen_tool_result = False # 标记是否已看到工具结果消息
            has_tool_calls = False # 标记是否有工具调用
            pending_answer = ""  # 暂存未确认的 AI 片段（无工具调用时可能为最终答案）
            latest_todos = []
            answer_parts = []

            async for mode, chunk in agent.astream(
                    {"messages": messages},
                    stream_mode=["updates", "messages"]
            ):
                if mode == "messages":
                    msg = chunk[0] if isinstance(chunk, tuple) else chunk

                    # 如果msg数据格式为ToolMessage，表示工具已经执行完成，设置seen_tool_result为True
                    # 之后产生的AIMessage就认为是最终产生的答案
                    if isinstance(msg, ToolMessage):
                        seen_tool_result = True
                        # 工具返回后，之前的 pending_answer 不是最终答案，清空
                        pending_answer = ""

                    elif isinstance(msg, AIMessage):
                        content = msg.content if isinstance(msg.content, str) else ""
                        if seen_tool_result and content:
                            # 工具已经返回，立即流式输出
                            answer_parts.append(content)
                            yield sse_event("answer", content)
                        else:
                            # 还未确定是否会有工具调用，先暂存
                            pending_answer += content


                # updates：表示agent运行中节点变更的信息
                elif mode == "updates":
                    for node_update in chunk.values():
                        if not isinstance(node_update, dict):
                            continue

                        # todos进度更新
                        # todos节点的消息输出
                        todos = node_update.get("todos")
                        if todos:
                            latest_todos = todos
                            yield sse_event("todos", [
                                {"content": t.get("content"), "status": t.get("status")}
                                for t in todos
                            ])

                        # 判断工具是否要开始执行：AIMessage中是否有tool_calls内容
                        node_messages = node_update.get("messages", [])
                        for msg in node_messages:
                            # AI消息带tool_calls → 工具开始执行
                            tool_calls = getattr(msg, "tool_calls", None)
                            if tool_calls:
                                has_tool_calls = True
                                seen_tool_result = False  # ← 重置：准备接收下一轮工具结果
                                pending_answer = ""  # 清空上一轮残留
                                for tc in tool_calls:
                                    yield sse_event("tool_start", {
                                        "name": tc.get("name"),
                                        "args": tc.get("args", {})
                                    })

                            # 策略分析结果单独推送
                            if isinstance(msg, ToolMessage) and msg.name == "strategy_tool":
                                strategy = self._parse_strategy(msg.content)
                                if strategy is not None:
                                    yield sse_event("strategy", strategy)

                            # 工具结果返回，ToolMessage产生表示工具已经执行完成
                            if isinstance(msg, ToolMessage):
                                yield sse_event("tool_end", {"name": msg.name})

            # 若无工具调用，且有暂存的AI片段，则作为最终答案输出
            if not has_tool_calls and pending_answer:
                answer_parts.append(pending_answer)
                yield sse_event("answer", pending_answer)

            # 仅在本轮正常完成后写回历史：
            # 只存“用户原问题 + 最终回答”，不存工具调用中间消息
            answer_text = "".join(answer_parts).strip()
            if redis_service is not None and session_id and answer_text:
                try:
                    redis_service.append_chat_turn(
                        user_id, session_id, query, answer_text
                    )
                except Exception as error:
                    logger.warning(f"会话历史写入失败: {error}")


            # 结束事件：附带todos最终状态与引用文档
            yield sse_event("done", {
                "todos": [
                    {"content": t.get("content"), "status": t.get("status")}
                    for t in latest_todos
                ],
                "references": self._collect_references(doc_store)
            })
        except Exception as e:
            logger.error(f"Agent执行异常: {e}", exc_info=True)
            yield sse_event("error", {"message": f"服务执行异常: {str(e)[:200]}"})
            yield sse_event("done", {"todos": [], "references": []})

    # 解析策略分析工具的返回内容
    @staticmethod
    def _parse_strategy(content) -> dict | None:
        try:
            raw = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
            return json.loads(raw)
        except Exception as e:
            logger.error(f"策略解析异常: {e}")
            return None

    # 收集本请求DocStore中的引用文档（doc_id + 摘要）
    @staticmethod
    def _collect_references(doc_store: DocStore) -> list[dict]:
        references = []
        for doc_id, doc in doc_store.items():
            references.append({
                "doc_id": doc_id,
                "snippet": doc_store.get_snippet(doc),
                "source": doc.metadata.get("source", "")
            })
        return references
