import uvicorn
from fastapi import FastAPI

from starlette.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from sympy.codegen.ast import continue_

from api.auth_api import auth_router
from api.chat_api import chat_router
from api.file_upload_api import file_upload_router
from api.review_api import review_router
from database.mysql_db import init_data, init_tables, init_db
from utils.logger import setup_logger

logger = setup_logger(__name__)


# 在系统启动时创建数据库
# asynccontextmanager: 异步上下文管理器，提交给fastapi，当fastapi启动时执行
# contextmanager：同步上下文管理器
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
        init_tables()
        init_data()
    except Exception as e:
        logger.error("初始化数据库失败", e)
        raise Exception("初始化数据库失败", e)

    yield



# 路由
app = FastAPI(lifespan=lifespan)
# app.include_router(chat_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(file_upload_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
# 合同智能审查模块路由
app.include_router(review_router, prefix="/api")




# 跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# 启动服务器
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="localhost",
        port=8088,
        reload=False,
    )