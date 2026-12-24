"""
生成jwt token
解析jwt token，验证有效性
"""
from datetime import datetime, timedelta

import jwt
from fastapi import HTTPException
from fastapi.params import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from database.mysql_db import User, get_db
from utils.config import secret_key, algorithm


# 生成token
def create_token(user: User):
    # 封装pay_load
    pay_load = {
        "username": user.username,
        "user_id": user.id,
        "exp": datetime.now() + timedelta(hours=24)
    }

    token = jwt.encode(pay_load, secret_key, algorithm)

    return token


# 从http请求中获取jwt token，通过前端请求中的authorization字段中获取
http_bearer = HTTPBearer()


# 验证jwt token
def get_current_user(
        credentials: HTTPAuthorizationCredentials = Depends(http_bearer),
        db: Session = Depends(get_db)
):
    # 获取前端请求中的token
    token = credentials.credentials
    if not token:
        raise HTTPException(401, "token不存在")

    pay_load = jwt.decode(token, secret_key, algorithm)

    if not pay_load:
        raise HTTPException(401, "非法token")

    username = pay_load["username"]

    user = db.query(User).filter(User.username == username).first()

    if user is None:
        raise HTTPException(401, "非法token")

    return user, token



