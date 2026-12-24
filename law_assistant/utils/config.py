import os

from dotenv import load_dotenv

# 从.env加载环境变量
load_dotenv()


# 大模型
# 千问模型
master_model_name = os.getenv("MASTER_MODEL_NAME")
strategy_model_name = os.getenv("STRATEGY_LLM_MODEL_NAME")
qwen_api_key = os.getenv("QWEN_API_KEY")
qwen_base_url = os.getenv("QWEN_BASE_URL")
# deepseek
deepseek_model_name = os.getenv("DEEPSEEK_MODEL_NAME")
deepseek_api_key = os.getenv("DEEPSEEK_API_KEY")
deepseek_base_url = os.getenv("DEEPSEEK_BASE_URL")

# 词嵌入模型
embeddings_model_name = os.getenv("EMBEDDINGS_MODEL_NAME")
# Neo4j
neo4j_url = os.getenv("NEO4J_URL")
neo4j_username = os.getenv("NEO4J_USER")
neo4j_password = os.getenv("NEO4J_PASSWORD")
neo4j_database = os.getenv("NEO4J_DATABASE")
# Es
es_url = os.getenv("ES_URL")
es_index_name = os.getenv("ES_INDEX_NAME")

# mysql数据库
connection_string = os.getenv("CONNECTION_STRING")

# jwt 配置
secret_key = os.getenv("SECRET_KEY","")
algorithm = os.getenv("ALGORITHM","")

# QQ邮箱
smtp_host = os.getenv("SMTP_HOST","")
smtp_port = os.getenv("SMTP_PORT","")
smtp_user = os.getenv("SMTP_USER","")
smtp_password = os.getenv("SMTP_PASSWORD","")

# Redis
redis_url = os.getenv("REDIS_URL","")

# 策略分析结果缓存时间（秒）
strategy_cache_ttl = int(os.getenv("STRATEGY_CACHE_TTL", "86400"))
# 进入 CrossEncoder 精排前的最大文档数
max_rerank_docs = int(os.getenv("MAX_RERANK_DOCS", "50"))
# 单路检索默认召回数
default_top_k = int(os.getenv("RETRIEVAL_TOP_K", "20"))
# 返回给Agent的文档摘要最大字符数
snippet_max_chars = int(os.getenv("SNIPPET_MAX_CHARS", "200"))

# ================ 合同审查 ===================
# 合同上传临时目录和审查报告输出目录，均相对于后端启动目录
review_upload_dir = os.getenv("REVIEW_UPLOAD_DIR", "tmp_review")
review_report_dir = os.getenv("REVIEW_REPORT_DIR", "review_reports")
# 单份合同最多处理的条款数，超出后截断，避免超长合同拖慢审查
review_max_clauses = int(os.getenv("REVIEW_MAX_CLAUSES", "80"))
# 每次 LLM 风险判定携带的条款数
review_batch_size = int(os.getenv("REVIEW_BATCH_SIZE", "5"))
# 是否默认检索法条依据；前端勾选时会覆盖该默认值
review_enable_legal_basis = os.getenv("REVIEW_ENABLE_LEGAL_BASIS", "false").lower() == "true"
# 每条风险条款返回的法条数量和最多处理的条款数
review_legal_basis_top_n = int(os.getenv("REVIEW_LEGAL_BASIS_TOP_N", "3"))
review_legal_basis_max_clauses = int(os.getenv("REVIEW_LEGAL_BASIS_MAX_CLAUSES", "6"))

# ================ 多轮对话 ===================
# 多轮对话：每个会话保留的最近问答轮数（只存最终问答，存 Redis）
chat_history_max_rounds = int(os.getenv("CHAT_HISTORY_MAX_ROUNDS", "5"))
# 会话历史过期时间（秒），默认 7 天
chat_history_ttl = int(os.getenv("CHAT_HISTORY_TTL", "604800"))



