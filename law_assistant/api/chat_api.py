"""
Agent RAG 聊天接口：
1. GET  /api/chat/ask   SSE流式问答（JWT认证）
2. POST /api/chat/invoke 非流式问答，一次性返回答案、todo列表与引用文档
"""
import re

from fastapi import APIRouter, Query, Depends, HTTPException
from starlette.responses import StreamingResponse

from database.mysql_db import User
from services.chat_service import AgentChatService
from utils.jwt_util import get_current_user

chat_router = APIRouter(prefix="/chat")

# seesion_id 只允许字符、数字、下划线、短横线、长度 8-64
SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")


# SSE流式问答
@chat_router.get("/ask")
async def ask(query: str = Query(..., max_length=2000),
              session_id: str | None = Query(None, max_length= 64),
              user_token: tuple[User, str] = Depends(get_current_user),
):
    user, _ = user_token
    if session_id is not None and not SESSION_ID_RE.match(session_id):
        raise HTTPException(status_code=400, detail="session_id 格式不正确")

    chat_service = AgentChatService()
    return StreamingResponse(
        chat_service.generator(query, user_id=user.id, session_id=session_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )