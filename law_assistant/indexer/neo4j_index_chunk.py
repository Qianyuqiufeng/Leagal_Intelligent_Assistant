"""
创建neo4j数据库
从文档中提取三元组，存入neo4j数据库：
1.文档加载和分割
2.大模型提取三元组
3.三元组处理
4.存入neo4j
"""
from typing import List, Dict

from langchain_core.documents import Document
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_neo4j import Neo4jGraph

from models.llm import deepseek_llm, master_llm
from utils.config import neo4j_url, neo4j_username, neo4j_password, neo4j_database

from utils.logger import setup_logger

logger = setup_logger(__name__)



class Neo4jIndex:
    # 初始化neo4j数据库连接
    def __init__(self, delete_flag: bool = False):
        self.delete_flag = delete_flag
        # 创建neo4j数据库连接
        self.graph = Neo4jGraph(
            url = neo4j_url,
            username = neo4j_username,
            password = neo4j_password,
            database=neo4j_database
        )



    # ========== 法律法规专用关系白名单 ==========
    VALID_RELATIONS = {
        "规定",  # 法条规定了某项内容
        "适用",  # 某法条/制度适用于某情形
        "约束",  # 对某主体的行为约束
        "赋予",  # 赋予某主体权利/资格
        "禁止",  # 禁止某种行为
        "要求",  # 要求履行某义务
        "引用",  # 引用其他法条
        "修订",  # 修订/废止旧法条
        "属于",  # 概念归属/分类
        "排除",  # 例外/排除适用情形
        "承担",  # 法律责任承担
        "定义",  # 法律概念定义
    }



    # ============================== 从文档中提取三元组 ==============================
    def extract_triplets(self, child_docs: list[Document]):
        """对每个子文档分别提取法律三元组"""

        prompt = ChatPromptTemplate.from_template("""
        你是一个法律知识图谱构建专家。请从以下法律法规文本片段中提取知识三元组。

        **提取规则**：
        1. 每个片段提取1-5条三元组
        2. 三元组格式：[{{"subject":"主体","predicate":"关系","object":"客体","constraint":"适用条件/但书"}}]
        3. 关系必须从以下白名单中选择：{valid_relations}
        4. 主体通常是：法律名称、编/章/节、条文编号、法律概念、主体（自然人/法人/国家机关）
        5. 客体通常是：权利义务内容、法律后果、适用对象、构成要件、程序要求
        6. constraint字段填写但书条款、除外情形、时间/地域/主体限制等；无条件则填空字符串
        7. 条文编号保持原文格式（如"第一百零三条"、"第3.2条"）
        8. 不要编造文本中不存在的信息

        **输出要求**：
        - 仅输出JSON数组，不要任何额外文字
        - 如果片段无可提取知识，返回空数组 []

        **待处理文本**：
        {content}
        """)

        chain = prompt | master_llm | JsonOutputParser()

        all_triples = [] # 存储所有文档的三元组列表
        total = len(child_docs)
        valid_rel_str = "、".join(sorted(self.VALID_RELATIONS)) # 将关系白名单转换为字符串，用于提示模型

        for idx, doc in enumerate(child_docs):
            # 去除空格和换行符，确保文本整洁
            content = doc.page_content.strip()
            # 跳过长度小于20的文档，避免浪费计算资源
            if len(content) < 20:
                continue


            try:
                logger.info(f"提取三元组 [{idx + 1}/{total}] parent_id={doc.metadata.get('parent_id', 'N/A')}")
                result = chain.invoke({
                    "content": content,
                    "valid_relations": valid_rel_str
                })
                # 添加源信息，方便后续查询和追溯
                source_info ={
                    "source": doc.metadata.get("source", ""),
                    "parent_id": doc.metadata.get("parent_id", ""),
                    "chunk_index": doc.metadata.get("chunk_index", -1)
                }
                # 将源信息添加到每个三元组中，并添加到总列表中
                for triple in result:
                    triple.update(source_info)
                    all_triples.append(triple)


            except Exception as e:
                # 记录错误信息，但继续处理下一个文档
                logger.warning(f"三元组提取失败 [{idx + 1}/{total}:{e}]")
                continue

        logger.info(f"三元组提取完成，共提取 {len(all_triples)} 条三元组")
        return all_triples



    # ================================= 法律三元组清洗 =========================================
    def clean_triples(self, triples: List[Dict]) -> List[Dict]:
        """对提取的法律三元组进行清洗和处理"""

        # 停用词，用来过滤掉如语气词等不相关的三元组
        STOP_WORDS = {
            "的", "了", "是", "在", "和", "与", "或", "等",
            "可以", "应当", "不得", "本法", "本条", "前款", "后款",
        }

        # 法律实体同义词归一化
        ENTITY_SYNONYMS = {
            "民法典": "中华人民共和国民法典",
            "《民法典》": "中华人民共和国民法典",
            "刑法": "中华人民共和国刑法",
            "《刑法》": "中华人民共和国刑法",
            "合同法": "中华人民共和国合同法",  # 注意：已废止，但历史文献可能出现
            "物权法": "中华人民共和国物权法",
            "自然人": "自然人",
            "公民": "自然人",
            "法人": "法人",
            "组织": "非法人组织",
        }

        # 关系归一化
        REL_MAP = {
            "规定了": "规定",
            "规定为": "规定",
            "适用于": "适用",
            "适合于": "适用",
            "约束了": "约束",
            "赋予了": "赋予",
            "授予": "赋予",
            "禁止了": "禁止",
            "不允许": "禁止",
            "要求了": "要求",
            "应当": "要求",
            "必须": "要求",
            "引用了": "引用",
            "参照": "引用",
            "修订了": "修订",
            "修改": "修订",
            "废止": "修订",
            "归属于": "属于",
            "系": "属于",
            "排除了": "排除",
            "除外": "排除",
            "不承担": "排除",
            "承担了": "承担",
            "负有": "承担",
            "定义为": "定义",
            "是指": "定义",
            "即": "定义",
        }


        cleaned, seen = [], set()


        for item in triples:
            # 去除字段两端的空格和引号
            s = item.get("subject", "").strip().strip('"').strip("'") # 获取主体
            p = item.get("predicate", "").strip().strip('"').strip("'") # 获取关系
            o = item.get("object", "").strip().strip('"').strip("'") # 获取客体
            c = item.get("constraint", "").strip().strip('"').strip("'") # 获取约束

            # 判断三元组是否完整, 不完整则过滤掉
            # 如果三元组的任意字段为空，或者主体和客体长度小于2，则跳过该三元组
            if not all([s, p, o]) or len(s) < 2 or len(o) < 2:
                continue

            # 停用词过滤
            if s in STOP_WORDS or o in STOP_WORDS:
                continue

            # 实体归一化, 将三元组实体中意思相近的标签名映射为统一的标签名
            s = ENTITY_SYNONYMS.get(s, s)
            o = ENTITY_SYNONYMS.get(o, o)

            # 关系归一化,把三元组关系中意思相近的标签映射为统一的标签名
            p = REL_MAP.get(p, p)

            # 白名单校验
            if p not in self.VALID_RELATIONS:
                logger.debug(f"跳过非白名单关系: '{p}'")
                continue

            # 自引用过滤
            if s == o:
                continue

            # 过长实体过滤(可能是整句误提取)
            if len(s) > 50 or len(o) > 50:
                continue

            key = (s, p, o, c)
            if key not in seen:
                seen.add(key)
                cleaned.append({
                    "subject": s,
                    "predicate": p,
                    "object": o,
                    "constraint": c,
                    "source": item.get("source", ""),
                    "parent_id": item.get("parent_id", ""),
                    "chunk_index": item.get("chunk_index", -1),
                })

        logger.info(f"三元组清洗完成，有效{len(cleaned)} 条(原始 {len(triples)} 条)")
        return cleaned

    # ========================================= 写入neo4j数据库 =============================================
    def add_triples(self, triples: List[Dict]) -> Dict:
        """将清洗后的三元组安全批量写入neo4j数据库"""
        try:
            if self.delete_flag:
                self.graph.query("MATCH (n) DETACH DELETE n")
                logger.info("Neo4j 数据库已清空")


            success_count = 0
            batch_size =100

            # 分批次添加数据一次性添加会导致崩溃
            for i in range(0, len(triples), batch_size):
                batch = triples[i:i + batch_size]

                query = """
                UNWIND $triples AS t
                MERGE (s:Entity {name: t.subject})
                ON CREATE SET s.source = t.source
                MERGE (o:Entity {name: t.object})
                ON CREATE SET o.source = t.source
                MERGE (s)-[r:RELATION {type: t.predicate}]->(o)
                ON CREATE SET 
                    r.constraint = t.constraint,
                    r.source = t.source,
                    r.parent_id = t.parent_id,
                    r.chunk_index = t.chunk_index
                """
                # 执行
                self.graph.query(query, params={"triples": batch})
                success_count += len(batch)

                logger.info(f"写入进度: [{min(i + batch_size, len(triples))}/{len(triples)}]")

            return  {
                "status": "success",
                "success_count": success_count,
                "total_count": len(triples),
            }



        except Exception as e:
            logger.error(f"三元组保存失败: {e}")
            return {"status": "error", "msg": str(e)}


    # =============================== 流程整合 =============================
    def create_neo4j_index(self, child_docs: List[Document]) -> Dict:
        """完整流程：提取 -> 清洗 -> 写入"""
        logger.info("开始创建Neo4j索引")
        raw_triples = self.extract_triplets(child_docs)
        cleaned_triples = self.clean_triples(raw_triples)
        result = self.add_triples(cleaned_triples)
        logger.info(f"Neo4j 索引创建完成: {result}")
        return result
