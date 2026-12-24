"""
合同审查模块共享常量。

集中维护合同类型、条款类型、风险等级和任务状态的展示文案，
避免后端接口、报告生成和前端展示出现不一致。
"""

# 合同类型编码与中文名称映射，前端下拉框和后端报告共用
CONTRACT_TYPE_LABELS = {
    "general": "通用合同",
    "lease": "租赁合同",
    "sale": "买卖合同",
    "labor": "劳动合同",
    "service": "服务合同",
    "loan": "借款合同",
}

# 条款分类编码与中文名称映射，用于前端展示和 Word 报告
CLAUSE_TYPE_LABELS = {
    "parties": "主体与资格",
    "subject": "标的与范围",
    "price": "价款与支付",
    "delivery": "交付与验收",
    "warranty": "质量与保证",
    "liability": "违约责任",
    "termination": "解除与终止",
    "dispute": "争议解决",
    "confidentiality": "保密义务",
    "ip": "知识产权",
    "force_majeure": "不可抗力",
    "other": "其他条款",
}

# 风险等级编码与中文名称映射
RISK_LEVEL_LABELS = {
    "high": "高风险",
    "medium": "中风险",
    "low": "低风险",
    "none": "无风险",
}

# 风险等级权重，用于规则结果与 LLM 结果合并时取更高风险
RISK_LEVEL_WEIGHT = {
    "none": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
}

# 审查任务状态编码与中文名称映射
STATUS_LABELS = {
    "pending": "等待审查",
    "parsing": "解析合同",
    "splitting": "切分条款",
    "checking": "规则检查",
    "judging": "智能审查",
    "reporting": "生成报告",
    "done": "审查完成",
    "failed": "审查失败",
}
