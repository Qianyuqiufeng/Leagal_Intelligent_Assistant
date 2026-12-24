from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.response import ApiResponse
from database.mysql_db import User, get_db
from services.email_service import EmailService
from services.redis_service import RedisService
from utils.jwt_util import create_token

auth_router = APIRouter(prefix="/auth")


# 用户登录参数类
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=32)
    password: str = Field(..., min_length=1, max_length=32)


# Depends：fastapi提供的依赖注入机制，在接口方法执行之前来执行依赖的方法
@auth_router.post("/login")
async def login(loginUser: LoginRequest, db: Session = Depends(get_db)):
    username = loginUser.username
    password = loginUser.password
    # 相当于：select * from user u where u.username = ?
    # sqlalchemy是懒加载机制，有实际的执行函数被调用时才执行sql，如：
    # first(): 获取第一条数据
    # scalar(): 获取第一行第一列数据
    # all(): 获取所有数据
    # count(): 统计数据条数
    # delete(): 删除
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        return ApiResponse(code=500, msg="用户不存在")
    if user.password != password:
        return ApiResponse(code=500, msg="密码错误")

    # 登录成功，生成jwt token
    token = create_token(user)

    return ApiResponse(code=200, msg="登录成功", data=token)


# 发送邮箱验证码
@auth_router.get("/vcode")
async def send_vcode(email: str = Query(...)):
    email_service = EmailService()
    # 生成验证码
    vcode = email_service.generate_vcode()
    # 发送验证码到邮箱
    result = email_service.send_vcode(email, vcode)

    if not result:
        return ApiResponse(code=500, msg="发送验证码失败")

    # 保存验证码到redis
    redis_service = RedisService()
    redis_result = redis_service.save_code(email, vcode)

    if not redis_result:
        return ApiResponse(code=500, msg="保存验证码失败")

    return ApiResponse(code=200, msg="发送验证码成功")


# 邮箱登录请求体参数
class LoginWithEmailRequest(BaseModel):
    email: str = Field(...)
    vcode: str = Field(...)


# 验证邮箱验证码
@auth_router.post("/login/email")
def login_with_email(
        req: LoginWithEmailRequest,
        db: Session = Depends(get_db)
):
    vcode = req.vcode
    email = req.email

    # 从redis中获取验证码
    redis_service = RedisService()
    code = redis_service.get_vcode(email)

    # 如果code为空表示验证码在redis中已被清除，则直接返回
    if code is None:
        return ApiResponse(code=500, msg="验证码不存在")

    # 如果redis中的验证码和用户输入的验证码不一致，则直接返回
    if code != vcode:
        return ApiResponse(code=500, msg="验证码不正确")

    # 在数据库中查询用户输入的邮箱地址
    # 如果不存在，则直接返回
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        return ApiResponse(code=500, msg="邮箱地址不存在")

    # 如果验证码正确，邮箱地址正确，则生成token令牌
    token = create_token(user)

    return ApiResponse(code=200, msg="登录成功", data=token)
