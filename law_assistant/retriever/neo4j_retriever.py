"""
根据用户问题检索三元组：
1.大模型从用户问题中提取实体
2.根据提取的实体在neo4j中检索三元组
3.对检索到的三元组去重
4.将三元组转换为文本，作为大模型回答的上下文
"""


from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_neo4j import Neo4jGraph

from models.llm import master_llm
from utils.config import neo4j_url
from utils.config import neo4j_username, neo4j_password, neo4j_database
from utils.logger import setup_logger

logger = setup_logger(__name__)

# 与 indexer/neo4j_index_chunk.py 的 ENTITY_SYNONYMS 保持一致
ENTITY_SYNONYMS = {
    "民法典": "中华人民共和国民法典",
    "《民法典》": "中华人民共和国民法典",
    "刑法": "中华人民共和国刑法",
    "《刑法》": "中华人民共和国刑法",
    "合同法": "中华人民共和国合同法",
    "物权法": "中华人民共和国物权法",
    "自然人": "自然人",
    "公民": "自然人",
    "法人": "法人",
    "组织": "非法人组织",
}


# 写入端 schema：关系类型固定为 RELATION，真正的谓词在 r.type
TRIPLE_RETURN = """
    s.name AS subject,
    r.type AS predicate,
    o.name AS object,
    r.constraint AS constraint,
    r.source AS source,
    r.parent_id AS parent_id,
    r.chunk_index AS chunk_index
"""

class Neo4jRetriever:
    # 初始化
    def __init__(self, top_k=10):
        self.graph = Neo4jGraph(
            url=neo4j_url,
            username=neo4j_username,
            password=neo4j_password,
            database=neo4j_database
        )
        self.top_k = top_k


    # 从用户问题中提取实体
    def extract(self,query: str) -> list[str]:
        prompt = ChatPromptTemplate.from_template("""
        从以下法律问题中提取关键实体，返回JSON数组。
        实体类型仅限：Law, Article, LegalConcept, Right, Obligation, Subject, Object, Procedure, Penalty, Standard。
        如果提取的实体有重复，则进行去重处理。
        不要提取"请""帮我"等非法律词汇
        
        例如：["民法典", "第一百四十三条", "善意取得", "买受人"]

        问题：{query}
        """)
        try:
            chain = prompt | master_llm | JsonOutputParser()
            result = chain.invoke({"query": query})
        except Exception as e:
            logger.error(f"Error extracting entities: {e}")
            return []

        if not isinstance(result, list):
            logger.warning("图谱实体提取结果不是列表，忽略: %r", result)
            return []

        entities, seen =[], set()
        for item in result:
            if not isinstance(item, str):
                continue
            entity  = item.strip().strip('"').strip("'")
            if not entity:
                continue
            entity = ENTITY_SYNONYMS.get(entity, entity)
            if entity not in seen:
                seen.add(entity)
                entities.append(entity)
        return entities


    # 根据实体检索三元组
    def retrieve_triples(self, entity_list: list[str]):
        """按实体查询所有直接关联的三元组（双向），并保持真实的 subject -> object 方向。"""
        if not entity_list:
            return []

        triples = []
        for entity in entity_list:
            # 出边：entity 是主语
            outgoings = self.graph.query(
                f"""
                MATCH (s:Entity {{name: $entity_name}})-[r:RELATION]->(o:Entity)
                RETURN {TRIPLE_RETURN}
                """,
                params={
                    "entity_name": entity
                }
            )
            # 入边：entity 是宾语；方向仍是 s -[]-> o，返回 s 为 subject、o 为 object
            incomings = self.graph.query(
                f"""
                MATCH (s:Entity)-[r:RELATION]->(o:Entity {{name: $entity_name}})
                RETURN {TRIPLE_RETURN}
                """,
                params={
                    "entity_name": entity,
                }
            )
            triples.extend(outgoings or [])
            triples.extend(incomings or [])
        return triples



    # 把检索到三元组去重, 转成字符串, 作为大模型的上下文
    # 三元组去重
    @staticmethod
    def dedup_triples(triples):
        # 去重
        unique_triples = []
        seen = set()

        for t in triples or []:
            key = (
                t["subject"],
                t["predicate"],
                t["object"],
                t["constraint"]
            )
            if key not in seen:
                seen.add(key)
                unique_triples.append(t)
        return unique_triples

    # 三元组封装
    def get_paths(self, query: str):
        # 提取用户问题中的实体
        entity_list = self.extract(query)
        # 根据实体检索三元组
        triples = self.retrieve_triples(entity_list)
        # 去重
        unique_triples = self.dedup_triples(triples)
        # 取前 top_k 个
        unique_triples = unique_triples[:self.top_k]

        # 将三元组封装成字典
        paths = []
        for t in unique_triples:
            constraint = t.get("constraint") or ""
            content = f"{t['subject']} - {t['predicate']} -> {t['object']}"
            if constraint:
                content += f", 条件: {constraint}"

            paths.append({
                "content": content,
                "metadata": {
                    "source": t.get("source") or "neo4j",
                    "subject": t["subject"],
                    "predicate": t["predicate"],
                    "object": t["object"],
                    "constraint": t.get("constraint") or "",
                    "parent_id": t.get("parent_id") or "",
                    "chunk_index": t.get("chunk_index"),
                },
            })
        return paths

    # 组装为模型上下文
    def get_context(self, query: str):
        paths = self.get_paths(query)
        context = "\n".join(path["content"] for path in paths)
        return context

