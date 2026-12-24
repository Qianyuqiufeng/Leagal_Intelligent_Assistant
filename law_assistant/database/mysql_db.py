"""
MySQL数据库配置
"""
from sqlalchemy import Integer, Column, String, create_engine, text, DateTime, JSON, func, select, Boolean
from sqlalchemy.dialects.mssql import TINYINT
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session

from utils.config import connection_string
from utils.logger import setup_logger

logger = setup_logger(__name__)



# declarative_base: 创建数据表和python类之间的映射关系
Base = declarative_base()




# 创建user表
class User(Base):
    # 定义数据表名称
    __tablename__ = "t_user"
    # 添加表注释
    __table_args__ = {"comment": "用户表"}

    # 定义表字段
    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键")
    username = Column(String(32), nullable=False, unique=True, comment="用户名")
    password = Column(String(32), nullable=False, comment="密码")
    email = Column(String(32), nullable=False, unique=True, comment="邮箱")
    tel = Column(String(11), nullable=False, unique=True, comment="电话号码")
    age = Column(TINYINT, comment="年龄")
    sex = Column(String(16), comment="性别")
    address = Column(String(200), comment="住址")
    # 封装为字典方法
    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "password": self.password,
            "email": self.email,
            "tel": self.tel,
            "age": self.age,
            "sex": self.sex,
            "address": self.address
        }


# 创建法律父文档存储表
class LegalParentDoc(Base):
    __tablename__="t_legal_parent_doc"
    __table_args__ = {"comment": "法律父文档存储表"}

    id =Column(String(36), primary_key=True, comment="doc_id (UUID)")
    title = Column(String(300), nullable=True, comment="文档标题")
    content = Column(LONGTEXT, nullable=False, comment="父文档原文")
    chunk_index = Column(Integer, nullable=False, comment="在原始文档中的分割序号")
    metadata_ = Column("metadata", JSON, nullable=True, comment="完整metadata快照")
    created_at = Column(DateTime, nullable=False, server_default=func.now(), comment="创建时间")

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "chunk_index": self.chunk_index,
            "metadata": self.metadata_,
            "created_at": str(self.created_at),
        }





# 合同审查任务表：记录一次合同审查的整体状态、进度、汇总和报告路径
class ReviewTask(Base):
    __tablename__ = "t_review_task"
    __table_args__ = {"comment": "合同审查任务表"}

    id = Column(String(36), primary_key=True, comment="任务ID")
    user_id = Column(Integer, nullable=False, index=True, comment="用户ID")
    file_name = Column(String(255), nullable=False, comment="合同文件名")
    file_path = Column(String(500), nullable=False, comment="合同文件路径")
    contract_type = Column(String(32), nullable=False, default="general", comment="合同类型")
    status = Column(String(32), nullable=False, default="pending", comment="任务状态")
    stage = Column(String(64), nullable=True, comment="当前阶段")
    progress = Column(Integer, nullable=False, default=0, comment="进度0-100")
    enable_legal_basis = Column(Boolean, nullable=False, default=False, comment="是否检索法条依据")
    # summary 是 MySQL 关键字，因此 Python 属性加下划线，数据库列名仍为 summary
    summary_ = Column("summary", JSON, nullable=True, comment="审查汇总")
    report_path = Column(String(500), nullable=True, comment="审查报告路径")
    error_msg = Column(String(500), nullable=True, comment="失败原因")
    created_at = Column(DateTime, nullable=False, server_default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now(), comment="更新时间")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "file_name": self.file_name,
            "contract_type": self.contract_type,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
            "enable_legal_basis": self.enable_legal_basis,
            "summary": self.summary_,
            "report_path": self.report_path,
            "error_msg": self.error_msg,
            "created_at": str(self.created_at) if self.created_at else None,
            "updated_at": str(self.updated_at) if self.updated_at else None,
        }


# 条款审查结果表：一条合同条款对应一条记录，保存风险等级、原因、建议和引用依据
class ReviewClause(Base):
    __tablename__ = "t_review_clause"
    __table_args__ = {"comment": "合同条款审查结果表"}

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键")
    task_id = Column(String(36), nullable=False, index=True, comment="任务ID")
    # clause_index=-1 表示“合同整体”虚拟条款，用于承载缺失条款等全文级风险
    clause_index = Column(Integer, nullable=False, comment="条款序号")
    clause_no = Column(String(64), nullable=True, comment="条款编号")
    clause_type = Column(String(32), nullable=False, default="other", comment="条款类型")
    title = Column(String(200), nullable=True, comment="条款标题")
    content = Column(LONGTEXT, nullable=False, comment="条款原文")
    risk_level = Column(String(16), nullable=False, default="none", comment="风险等级")
    risk_types = Column(JSON, nullable=True, comment="风险类型列表")
    reason = Column(LONGTEXT, nullable=True, comment="风险原因")
    suggestion = Column(LONGTEXT, nullable=True, comment="修改建议")
    legal_basis = Column(JSON, nullable=True, comment="法条依据")
    rule_hits = Column(JSON, nullable=True, comment="命中的规则")
    # accepted: pending 未处理 / accepted 已采纳 / ignored 已忽略
    accepted = Column(String(16), nullable=False, default="pending", comment="采纳状态")
    feedback = Column(String(500), nullable=True, comment="用户反馈")
    created_at = Column(DateTime, nullable=False, server_default=func.now(), comment="创建时间")

    def to_dict(self):
        return {
            "id": self.id,
            "task_id": self.task_id,
            "clause_index": self.clause_index,
            "clause_no": self.clause_no,
            "clause_type": self.clause_type,
            "title": self.title,
            "content": self.content,
            "risk_level": self.risk_level,
            "risk_types": self.risk_types or [],
            "reason": self.reason,
            "suggestion": self.suggestion,
            "legal_basis": self.legal_basis or [],
            "rule_hits": self.rule_hits or [],
            "accepted": self.accepted,
            "feedback": self.feedback,
        }


# 初始化引擎
_engine = None
def init_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(
            connection_string,
            pool_size=20, # 连接池大小
            max_overflow=10, # 连接池最大溢出数
            pool_pre_ping=True, # 连接池预检，验证连接是否有效
            pool_recycle=3600, # 连接池回收时间，单位秒
        )
    return _engine


# 初始化Session会话
# sessionmaker：会话的工厂函数，每调用一次就会产生一个新会话
# autoflush：控制数据是否刷新的开关，为True表示加载已修改但未提交的数据
# autocommit：控制数据是否自动提交的开关，方便数据进行回滚，为True表示自动提交
_session = None
def init_session():
    global _session
    if _session is None:
        engine = init_engine()
        _session = sessionmaker(autoflush=False, autocommit=False, bind=engine)

    return _session



# 创建数据库
def init_db():
    # 初始化数据库引擎
    engine = create_engine(
        url="mysql+pymysql://root:030812@localhost:3306"
    )

    try:
        with engine.connect() as conn:
            conn.execute(
                text("CREATE DATABASE IF NOT EXISTS law_assistant_db CHARACTER SET utf8mb4")
            )
        logger.info("创建数据库成功")
    except Exception as e:
        logger.error("创建数据库失败", e)



# 初始化数据表
def init_tables():
    try:
        engine = init_engine()
        Base.metadata.create_all(engine)
        logger.info("创建数据表成功")
    except Exception as e:
        logger.error("创建数据表失败", e)


# 初始化表数据
def init_data():
    SessionLocal = init_session()
    db: Session = SessionLocal()
    # 查询表中是否已存在数据
    existing_user = db.execute(select(User).where(User.username == 'admin')).scalar_one_or_none()

    if existing_user:
        logger.info("初始用户表已存在，无需初始化")
        return
    try:

        # 初始化用户表
        users = [
            User(
                username="admin",
                password="123456",
                email="3326823124@qq.com",
                tel="15736047501",
                age=20,
                sex="男",
                address="重庆市渝北区"
            )
        ]

        db.add_all(users)
        db.commit()
        db.flush()

        logger.info("初始化表 数据 成功")
    except Exception as e:
        logger.error("初始化表 数据 失败", e)
        db.rollback() # 回滚
        raise
    finally:
        db.close()


# 获取数据库会话
def get_db():
    SessionLocal = init_session()
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()