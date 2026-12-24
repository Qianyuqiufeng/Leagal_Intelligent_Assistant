"""
合同智能审查接口。

提供：
- POST   /api/review/tasks                  上传合同并创建审查任务
- GET    /api/review/tasks                  任务列表
- GET    /api/review/tasks/{id}             任务详情
- GET    /api/review/tasks/{id}/stream      SSE 进度流
- GET    /api/review/tasks/{id}/report      下载审查报告
- POST   /api/review/clauses/{id}/feedback  采纳/忽略审查建议
"""
import os
import uuid
from types import SimpleNamespace

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from api.response import ApiResponse
from database.mysql_db import User, get_db
from review.constants import CONTRACT_TYPE_LABELS
from services.review_service import ReviewService
from utils.config import review_upload_dir
from utils.jwt_util import get_current_user

review_router = APIRouter(prefix="/review")

# 合同文件格式与大小限制
ALLOWED_SUFFIXES = {".pdf", ".doc", ".docx", ".txt", ".md"}
MAX_FILE_SIZE = 20 * 1024 * 1024


class FeedbackRequest(BaseModel):
    """用户对条款审查建议的反馈。"""
    action: str = Field(default="accepted")
    feedback: str = Field(default="", max_length=500)


@review_router.post("/tasks")
async def create_review_task(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    contract_type: str = Form("general"),
    enable_legal_basis: bool = Form(False),
    user_token: tuple[User, str] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """接收合同文件，落盘后创建异步审查任务。"""
    user, _ = user_token
    file_name = os.path.basename((file.filename or "").replace("\\", "/"))
    suffix = os.path.splitext(file_name)[1].lower()
    if suffix not in ALLOWED_SUFFIXES:
        return ApiResponse(code=400, msg="仅支持 pdf、doc、docx、txt、md 格式的合同文件")

    # 读取并校验文件大小，避免超大文件占用内存和磁盘
    content = await file.read()
    if not content:
        return ApiResponse(code=400, msg="上传文件为空")
    if len(content) > MAX_FILE_SIZE:
        return ApiResponse(code=400, msg="合同文件不能超过20MB")

    # 使用 UUID 作为落盘文件名，避免同名合同互相覆盖
    os.makedirs(review_upload_dir, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    file_path = os.path.join(review_upload_dir, stored_name)
    with open(file_path, "wb") as target:
        target.write(content)

    if contract_type not in CONTRACT_TYPE_LABELS:
        contract_type = "general"

    # 先落库任务，再交给 BackgroundTasks 异步执行审查
    service = ReviewService()
    task_id = service.create_task(
        db=db,
        user_id=user.id,
        file_path=file_path,
        file_name=file_name or stored_name,
        contract_type=contract_type,
        enable_legal_basis=enable_legal_basis,
    )
    background_tasks.add_task(service.run_review, task_id)

    return ApiResponse(code=200, msg="审查任务已创建", data={"task_id": task_id})


@review_router.get("/tasks")
async def list_review_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    user_token: tuple[User, str] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """分页查询当前用户可见的审查任务。"""
    user, _ = user_token
    data = ReviewService().list_tasks(db, user, page, page_size)
    return ApiResponse(code=200, msg="查询成功", data=data)


@review_router.get("/tasks/{task_id}")
async def get_review_task(
    task_id: str,
    user_token: tuple[User, str] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查询任务详情与条款级审查结果。"""
    user, _ = user_token
    try:
        data = ReviewService().get_task_detail(db, task_id, user)
    except PermissionError as error:
        return ApiResponse(code=403, msg=str(error))
    if data is None:
        return ApiResponse(code=404, msg="审查任务不存在")
    return ApiResponse(code=200, msg="查询成功", data=data)


@review_router.get("/tasks/{task_id}/stream")
async def stream_review_task(
    task_id: str,
    user_token: tuple[User, str] = Depends(get_current_user),
):
    """SSE 推送审查阶段和进度。"""
    user, _ = user_token
    # 流式响应会在请求会话关闭后才迭代，因此提前取出用户字段，避免 ORM 对象失效
    principal = SimpleNamespace(id=user.id, username=user.username)
    return StreamingResponse(
        ReviewService().stream_events(task_id, principal),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@review_router.get("/tasks/{task_id}/report")
async def download_review_report(
    task_id: str,
    user_token: tuple[User, str] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """下载审查报告，根据实际文件后缀返回对应 Content-Type。"""
    user, _ = user_token
    try:
        result = ReviewService().get_report(db, task_id, user)
    except PermissionError as error:
        return ApiResponse(code=403, msg=str(error))
    if result is None:
        return ApiResponse(code=404, msg="审查报告不存在或尚未生成")

    report_path, file_name = result
    suffix = os.path.splitext(report_path)[1].lower()
    if suffix == ".docx":
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        media_type = "application/msword"
    download_name = f"{os.path.splitext(file_name)[0]}_审查报告{suffix}"
    return FileResponse(report_path, media_type=media_type, filename=download_name)


@review_router.post("/clauses/{clause_id}/feedback")
async def submit_clause_feedback(
    clause_id: int,
    payload: FeedbackRequest,
    user_token: tuple[User, str] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """保存用户对某条审查建议的采纳/忽略状态。"""
    user, _ = user_token
    try:
        updated = ReviewService().update_feedback(
            db,
            clause_id,
            user,
            payload.action,
            payload.feedback,
        )
    except PermissionError as error:
        return ApiResponse(code=403, msg=str(error))
    except ValueError as error:
        return ApiResponse(code=400, msg=str(error))
    if not updated:
        return ApiResponse(code=404, msg="审查条款不存在")
    return ApiResponse(code=200, msg="反馈已保存")
