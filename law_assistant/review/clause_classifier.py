"""
条款分类器。

采用轻量关键词加权打分，将条款归入主体、标的、价款、交付、违约责任、
争议解决等类别。分类结果用于：
1. 规则引擎判断合同是否缺少某类必备条款；
2. 前端和报告中展示条款类型；
3. 法条检索时构造更精确的查询。
"""
from review.clause_splitter import Clause


# 每个条款类型对应一组关键词及权重，权重越高越能代表该类型
CLAUSE_KEYWORDS = {
    "parties": [
        ("甲方", 2),
        ("乙方", 2),
        ("丙方", 1),
        ("身份证", 2),
        ("统一社会信用代码", 3),
        ("营业执照", 2),
        ("法定代表人", 2),
        ("住所", 1),
        ("联系方式", 1),
    ],
    "subject": [
        ("服务内容", 3),
        ("咨询服务", 3),
        ("服务事项", 3),
        ("工作内容", 3),
        ("合同标的", 3),
        ("标的物", 3),
        ("租赁物", 3),
        ("借款金额", 3),
        ("项目范围", 2),
        ("合作内容", 2),
        ("权利义务", 1),
    ],
    "price": [
        ("价款", 3),
        ("价格", 2),
        ("支付", 3),
        ("付款", 3),
        ("金额", 2),
        ("费用", 2),
        ("报酬", 3),
        ("工资", 3),
        ("利息", 2),
        ("定金", 3),
        ("预付款", 3),
        ("押金", 2),
        ("结算", 2),
        ("发票", 2),
        ("税率", 2),
    ],
    "delivery": [
        ("交付", 3),
        ("交货", 3),
        ("验收", 3),
        ("履行期限", 2),
        ("交付时间", 2),
        ("交付地点", 2),
        ("供货", 2),
        ("工期", 2),
        ("服务期限", 2),
    ],
    "warranty": [
        ("质量", 3),
        ("保证", 2),
        ("保修", 3),
        ("质保", 3),
        ("瑕疵", 2),
        ("标准", 2),
        ("合格", 2),
        ("维修", 2),
    ],
    "liability": [
        ("违约责任", 4),
        ("违约金", 4),
        ("赔偿", 3),
        ("损失", 2),
        ("责任", 2),
        ("罚款", 2),
        ("滞纳金", 3),
    ],
    "termination": [
        ("解除", 3),
        ("终止", 3),
        ("解除权", 4),
        ("终止条件", 3),
        ("提前通知", 3),
        ("合同期满", 2),
        ("续约", 2),
        ("续签", 2),
    ],
    "dispute": [
        ("争议解决", 4),
        ("争议", 2),
        ("仲裁", 4),
        ("诉讼", 4),
        ("管辖", 4),
        ("法院", 3),
        ("仲裁委员会", 4),
    ],
    "confidentiality": [
        ("保密", 4),
        ("商业秘密", 4),
        ("机密", 3),
        ("保密义务", 4),
        ("保密信息", 4),
    ],
    "ip": [
        ("知识产权", 4),
        ("著作权", 4),
        ("专利", 4),
        ("商标", 4),
        ("成果归属", 4),
        ("所有权", 2),
        ("使用权", 2),
    ],
    "force_majeure": [
        ("不可抗力", 4),
        ("自然灾害", 3),
        ("疫情", 2),
        ("战争", 2),
        ("政府行为", 3),
    ],
}


def _score(text: str, keywords: list[tuple[str, int]]) -> int:
    """计算文本在某一类关键词上的加权得分。"""
    return sum(weight for keyword, weight in keywords if keyword in text)


def classify_clause(clause: Clause) -> str:
    """返回单条条款最可能的类型编码，无法判断时返回 other。"""
    text = f"{clause.title}\n{clause.content}"
    best_type = "other"
    best_score = 0
    for clause_type, keywords in CLAUSE_KEYWORDS.items():
        score = _score(text, keywords)
        if score > best_score:
            best_type = clause_type
            best_score = score
    return best_type


def classify_clauses(clauses: list[Clause]) -> dict[int, str]:
    """批量分类，返回 clause_index -> 条款类型编码。"""
    return {clause.clause_index: classify_clause(clause) for clause in clauses}
