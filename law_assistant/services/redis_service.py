"""
redis服务类
功能：
1. 保存随机验证码 / 读取随机验证码
2. 检索策略分析结果缓存（Agent RAG新增）

self.client.lpush(): 从左边添加
self.client.rpush()：从右边添加
self.client.lpop()：从左边获取
self.client.rpop()：从右边获取
这四个方法组合使用可以实现简单的栈、对列的数据结构操作
"""
import json

import redis

from utils.config import chat_history_max_rounds, chat_history_ttl, redis_url
from utils.config import redis_url
from utils.logger import setup_logger

logger = setup_logger(__name__)


class RedisService:
    def __init__(self):
        # decode_responses: 为True表示将redis中utf8字符解码为中文
        self.client = redis.Redis.from_url(
            url=redis_url,
            decode_responses=True
        )

    # 保存验证码
    def save_code(self, email, vcode):
        try:
            key = f"code:{email}"
            self.client.setex(key, 300, vcode)
            return True
        except Exception as e:
            logger.error(f"保存验证码失败: {e}")
            return False

    # 获取验证码
    def get_vcode(self, email):
        try:
            key = f"code:{email}"
            vcode = self.client.get(key)
            return vcode
        except Exception as e:
            logger.error(f"获取验证码失败: {e}")
            return None

    # ==================== 策略分析缓存（Agent RAG） ====================

    # 缓存策略分析结果，同类问题零成本复用；失败不影响主流程
    def set_strategy(self, query_hash: str, strategy: dict, ttl: int = 86400) -> bool:
        try:
            key = f"rag:strategy:{query_hash}"
            # ensure_ascii：如果为True表示将中文转换为unicode编码，如果为False则保持中文不被转换，
            # 该属性一般用在有中文的场景下
            self.client.setex(key, ttl, json.dumps(strategy, ensure_ascii=False))
            return True
        except Exception as e:
            logger.warning(f"策略缓存写入失败（降级为无缓存）: {e}")
            return False

    # 读取策略缓存，未命中或异常返回None
    def get_strategy(self, query_hash: str) -> dict | None:
        try:
            key = f"rag:strategy:{query_hash}"
            value = self.client.get(key)
            if value is None:
                return None
            return json.loads(value)
        except Exception as e:
            logger.warning(f"策略缓存读取失败: {e}")
            return None

    # ============= 会话短期记忆(多轮对话) ============
    @staticmethod
    def _chat_history_key(user_id: int, session_id:str) -> str:
        return f"chat_history:{user_id}:{session_id}"

    def get_chat_history(self,user_id:int, session_id:str, limit:int = 5) -> list:
        """读取某会话最近 limit 轮对话；失败或无记录返回空列表。"""
        try:
            raw = self.client.get(self._chat_history_key(user_id, session_id))
            if not raw:
                return []
            turns = json.loads(raw)
            if not isinstance(turns,list):
                return []
            return turns[-limit:]
        except Exception as e:
            logger.warning(f"读取会话历史失败: {e}")
            return []

    def append_chat_turn(self,user_id: int, session_id: str, user: str, assistant: str) -> bool:
        """追加一轮对话，只保留最近 N 轮，并刷新 TTL。 TTL：会话历史缓存有效期"""
        try:
            key = self._chat_history_key(user_id, session_id)
            turns = self.get_chat_history(user_id, session_id, chat_history_max_rounds)
            turns.append({
                "user": user[:2000],
                "assistant": assistant[:4000],
            })
            turns = turns[-chat_history_max_rounds:]
            self.client.setex(key, chat_history_ttl, json.dumps(turns, ensure_ascii=False))
            return True
        except Exception as e:
            logger.warning(f"追加会话历史写入失败(降级为单轮): {e}")
            return False

    def clear_chat_history(self, user_id: int, session_id: str) -> bool:
        """显示删除某个会话历史"""
        try:
            self.client.delete(self._chat_history_key(user_id, session_id))
            return True
        except Exception as e:
            logger.warning(f"删除会话历史失败: {e}")
            return False
