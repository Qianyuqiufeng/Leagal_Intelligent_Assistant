"""
文件上传API
"""
import os

from fastapi import APIRouter, Depends
from fastapi import File, UploadFile
from sqlalchemy.orm import Session

from database.mysql_db import get_db
from indexer.rag_index import create_index

# 路由
file_upload_router = APIRouter(prefix="/admin")


@file_upload_router.post("/upload")
async def upload_file(
        file: UploadFile = File(...),
        db: Session = Depends(get_db),
        vector_delete_flag: bool = False,
        bm25_delete_flag: bool =False,
        neo4j_delete_flag: bool = False
):
    file_name = file.filename

    # 在当前目录下创建临时保存目录，目录存在则不重复创建
    dir_path = "tmp_upload"
    os.makedirs(dir_path, exist_ok=True)

    # 读取file中的内容
    content = await file.read()

    # 拼接文件保存路径
    file_path = os.path.join(dir_path,file_name)
    # 将上传文件的内容写入到临时文件中
    with open(file_path, "wb") as f:
        f.write(content)

    create_index(
        file_path = file_path,
        file_name = file_name,
        db = db,
        vector_delete_flag = vector_delete_flag,
        bm25_delete_flag = bm25_delete_flag,
        neo4j_delete_flag = neo4j_delete_flag
    )

