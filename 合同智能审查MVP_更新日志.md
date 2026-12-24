# 合同智能审查 MVP 更新日志

> 版本：v0.1.0
> 更新时间：2026-10-25
> 更新范围：在原有「法律 RAG 智能问答」基础上，新增「合同智能审查」子系统
> 关键词：合同解析、条款切分、规则引擎、LLM 风险判定、RAG 法条依据、异步任务、SSE、Word 报告

---

## 一、本次更新概览

原有项目只有法律问答能力，本次新增一条完整的任务型业务链路：

```text
上传合同 → 解析文件 → 切分条款 → 条款分类 → 规则检查
→ LLM 风险判定 → 可选法条检索 → 汇总评分 → 生成审查报告 → 人工采纳/忽略
```

新增能力包括：

- 支持 pdf、doc、docx、txt、md 合同文件上传。
- 自动识别「第X条」「一、」「1.」等条款编号并切分。
- 对条款进行主体、标的、价款、交付、违约责任、争议解决等分类。
- 35 条可配置审查规则，覆盖违约金、定金、预付款、付款周期、单方解除、无限责任、竞业限制等高频风险。
- 规则引擎负责确定性风险，LLM 负责语义类风险，二者结果合并，避免模型漏判。
- 可选复用原有 Chroma + Elasticsearch + RRF 检索，为风险条款补充法条依据。
- 异步任务执行，前端通过 SSE 或轮询查看进度。
- 输出综合评分、风险分布、主要风险、条款级风险原因和修改建议。
- 支持 Word 报告下载；未安装 python-docx 时自动回退为 Word 兼容的 `.doc` HTML 报告。
- 支持对每条建议进行“采纳 / 忽略”反馈。

本次没有改动原有登录、法律问答、文档建库三条主链路的业务逻辑，只在导航和启动路由中接入新模块。

---

## 二、整体流程

```mermaid
flowchart LR
    A[上传合同] --> B[合同解析]
    B --> C[条款切分]
    C --> D[条款分类]
    D --> E[规则引擎]
    E --> F[LLM 风险判定]
    F --> G{是否开启法条检索}
    G -->|是| H[Chroma + ES + RRF]
    G -->|否| I[汇总评分]
    H --> I
    I --> J[生成审查报告]
    J --> K[前端展示/下载/反馈]
```

任务状态流转：

```text
pending → parsing → splitting → checking → judging → reporting → done
                                                          ↘ failed
```

---

## 三、新增文件清单

### 后端

| 文件 | 作用 |
| --- | --- |
| `law_assistant/review/__init__.py` | 合同审查模块包声明 |
| `law_assistant/review/constants.py` | 合同类型、条款类型、风险等级、任务状态常量 |
| `law_assistant/review/contract_loader.py` | 合同文件加载与文本块提取 |
| `law_assistant/review/clause_splitter.py` | 条款识别、切分与超长条款拆分 |
| `law_assistant/review/clause_classifier.py` | 基于关键词加权的条款分类 |
| `law_assistant/review/rule_engine.py` | 规则加载、匹配与合同级缺失检查 |
| `law_assistant/review/rules/contract_rules.json` | 35 条合同审查规则配置 |
| `law_assistant/review/risk_judge.py` | LLM 批量风险判定与规则结果合并 |
| `law_assistant/review/legal_basis.py` | 可选法条依据检索 |
| `law_assistant/review/report_builder.py` | Word/HTML 审查报告生成 |
| `law_assistant/services/review_service.py` | 审查任务编排、状态管理、SSE、权限校验 |
| `law_assistant/api/review_api.py` | 合同审查 REST API |

### 前端

| 文件 | 作用 |
| --- | --- |
| `law_assistant_front/src/api/review.js` | 审查接口、报告下载、SSE 封装 |
| `law_assistant_front/src/views/Review.vue` | 合同上传、审查任务列表 |
| `law_assistant_front/src/views/ReviewDetail.vue` | 审查进度、条款风险详情、反馈与下载 |

---

## 四、后端新增 .py 文件详解

### 1. `review/__init__.py`

合同智能审查模块的包入口，当前只包含模块说明，便于后续在该包下继续扩展文书生成、类案检索等能力。

---

### 2. `review/constants.py`

集中维护所有展示文案和枚举值，避免后端接口、Word 报告、前端页面各写一份导致不一致。

主要内容：

| 常量 | 作用 |
| --- | --- |
| `CONTRACT_TYPE_LABELS` | 合同类型编码到中文名称的映射，如 `lease → 租赁合同` |
| `CLAUSE_TYPE_LABELS` | 条款类型编码到中文名称的映射，如 `liability → 违约责任` |
| `RISK_LEVEL_LABELS` | 风险等级编码到中文名称的映射 |
| `RISK_LEVEL_WEIGHT` | 风险等级权重，用于规则结果和 LLM 结果取更高风险 |
| `STATUS_LABELS` | 任务状态编码到中文名称的映射 |

---

### 3. `review/contract_loader.py`

负责把不同格式的合同文件统一转换成 `ContractDocument`。

核心结构：

```python
@dataclass
class ContractDocument:
    title: str
    blocks: list[str]
```

`blocks` 是按段落或表格拆分的文本块列表，后续条款切分器直接消费。

主要函数：

| 函数 | 功能 |
| --- | --- |
| `load_contract(path, file_name)` | 加载入口，按后缀分流并返回 `ContractDocument` |
| `_read_docx(path)` | 直接解析 docx 内部的 `word/document.xml`，提取段落和表格 |
| `_read_plain(path)` | 读取 txt/md，按行拆成文本块 |
| `_read_with_loader(path)` | pdf/doc 复用现有 MinerU 加载器 |
| `_detect_title(blocks, file_name)` | 优先识别正文中的合同/协议标题，否则使用文件名 |

设计说明：

- docx 不依赖 python-docx，使用标准库 `zipfile + xml.etree` 直接读取，减少安装成本。
- 表格统一转换成 `[表格]\n单元格 | 单元格` 的文本块，避免表格内容丢失。
- pdf/doc 继续使用项目原有的 MinerU，保持与法律文档解析链路一致。

---

### 4. `review/clause_splitter.py`

负责从合同文本块中识别条款并切分。

核心结构：

```python
@dataclass
class Clause:
    clause_index: int
    clause_no: str
    title: str
    content: str
    is_table: bool
```

主要函数：

| 函数 | 功能 |
| --- | --- |
| `split_contract(document)` | 切分入口，返回 `list[Clause]` |
| `_heading(block)` | 判断文本块是否为条款标题 |
| `_clean_title(text)` | 清理标题空白和标点，限制长度 |
| `_clause_from_parts(...)` | 将缓冲区内容组装成一条条款 |
| `_flush(buffer, clauses)` | 结束当前条款并写入结果 |
| `_split_long_clause(clause)` | 将超过 2500 字的条款按句子边界拆分 |
| `_fallback_split(blocks)` | 无条款编号时按段落兜底切分 |

支持的编号格式：

- `第X条`
- `第X章`、`第X节`
- `1.`、`1.2`、`1.2.1`
- `一、`、`二、`

其他处理：

- 表格单独成条。
- 过短文本块会被合并，避免产生大量无意义条款。
- 超长条款拆成多条，编号追加 `-1`、`-2`，防止单条超出 LLM 上下文。
- 最终重新生成连续的 `clause_index`。

---

### 5. `review/clause_classifier.py`

轻量条款分类器，使用关键词加权打分，不额外调用大模型。

支持的条款类型：

```text
主体与资格、标的与范围、价款与支付、交付与验收、质量与保证、
违约责任、解除与终止、争议解决、保密义务、知识产权、不可抗力、其他条款
```

主要函数：

| 函数 | 功能 |
| --- | --- |
| `classify_clause(clause)` | 返回单条条款最可能的类型编码 |
| `classify_clauses(clauses)` | 批量分类，返回 `clause_index → 类型编码` |
| `_score(text, keywords)` | 计算文本在某一类关键词上的加权得分 |

用途：

- 规则引擎判断合同是否缺少某类必备条款。
- 前端和报告展示条款类型。
- 法条检索时构造更精确的查询。

---

### 6. `review/rule_engine.py`

规则引擎负责所有确定性风险检查。

规则分为两类：

| 类型 | 作用 |
| --- | --- |
| `clause` | 对单条条款做关键词、正则或数值阈值判断 |
| `contract` | 检查合同整体是否缺少必备条款或存在冲突 |

支持的匹配方式：

| `match` | 说明 |
| --- | --- |
| `contains_any` | 命中任意关键词即触发 |
| `contains_all` | 必须同时命中所有关键词，例如“仲裁 + 人民法院” |
| `regex` | 正则匹配固定表述 |
| `numeric` | 提取比例、天数、月数等数值后与阈值比较 |
| `missing_any` | 合同级规则，检查是否缺少某类条款或关键词 |

主要类与方法：

| 成员 | 功能 |
| --- | --- |
| `RuleEngine` | 规则引擎主类 |
| `_load_rules(path)` | 读取 JSON 规则 |
| `_applies(rule, contract_type)` | 判断规则是否适用于当前合同类型 |
| `evaluate(clauses, contract_type)` | 执行全部规则，返回条款命中、合同级命中、条款分类 |
| `_evaluate_clause_rule(rule, clause)` | 执行单条条款规则 |
| `_evaluate_contract_rule(...)` | 执行合同级缺失/冲突规则 |

返回结构：

```python
{
    "clause_hits": {clause_index: [hit, ...]},
    "contract_hits": [hit, ...],
    "clause_types": {clause_index: clause_type}
}
```

---

### 7. `review/rules/contract_rules.json`

规则配置文件，共 35 条：

- 26 条条款级规则。
- 9 条合同级规则。
- 按严重程度：高风险 15 条、中风险 18 条、低风险 2 条。

规则覆盖的主要风险：

- 违约金比例超过 30%。
- 定金超过合同总额 20%。
- 预付款比例超过 50%。
- 付款周期超过 90 日。
- 试用期超过 6 个月。
- 单方解除权、无需通知解除。
- 无限连带责任、放弃抗辩、放弃诉讼。
- 知识产权全部转移。
- 自动续约、验收标准模糊、保密义务不对等。
- 不可抗力范围过宽、仲裁与诉讼并存。
- 管辖地点不利、放弃法定权利、价款条款不明确。
- 赔偿责任上限、适用境外法律、个人信息处理。
- 竞业限制、押金不退、单方变更权、赔偿范围过宽。
- 保密期限过长。

合同级缺失检查：

- 缺少争议解决条款。
- 缺少违约责任条款。
- 缺少解除与终止条款。
- 缺少价款与支付条款。
- 缺少标的与范围条款。
- 缺少交付与验收条款。
- 缺少保密条款。
- 缺少知识产权条款。
- 缺少社会保险条款。

单条规则结构示例：

```json
{
  "code": "LIABILITY_PENALTY_HIGH",
  "name": "违约金比例过高",
  "risk_type": "违约责任",
  "severity": "high",
  "contract_types": ["*"],
  "scope": "clause",
  "match": "numeric",
  "value_regexes": ["..."],
  "operator": ">",
  "threshold": 30,
  "message": "风险说明",
  "suggestion": "修改建议"
}
```

---

### 8. `review/risk_judge.py`

负责调用大模型对条款做语义风险判定，并与规则结果合并。

核心数据模型：

| 模型 | 作用 |
| --- | --- |
| `ClauseRiskItem` | 单条条款的 LLM 判定结果 |
| `ClauseRiskBatch` | 一批条款的判定结果 |

主要类与方法：

| 成员 | 功能 |
| --- | --- |
| `RiskJudge` | 风险判定器 |
| `_payload(...)` | 构造精简的 LLM 输入，限制条款长度和规则数量 |
| `_invoke(...)` | 优先结构化输出，失败后退回普通文本 JSON 解析 |
| `judge(...)` | 分批调用 LLM，支持进度回调 |
| `merge(...)` | 合并规则结果与 LLM 结果 |
| `_fallback_item(...)` | LLM 失败时用规则结果兜底 |
| `_normalize_level(...)` | 兼容“高风险/medium”等不同风险等级写法 |

合并策略：

- 风险等级取规则结果和 LLM 结果中的更高值。
- 风险类型取并集。
- 风险原因和修改建议同时保留。
- LLM 漏返回的条款用规则结果补齐，保证每条条款都有结果。

---

### 9. `review/legal_basis.py`

可选的法条依据检索服务。

执行逻辑：

1. 延迟导入 Chroma、Elasticsearch 相关模块。
2. 初始化向量检索器和 BM25 检索器。
3. 使用 `RrfEnsembleRetriever` 做加权 RRF 融合。
4. 返回 `top_k` 条法条依据的来源、摘要和融合分数。

设计说明：

- 延迟导入，未开启法条检索时不会初始化 Chroma/ES 客户端。
- 检索失败只记录警告并返回空列表，不影响主审查流程。
- 默认只对高/中风险条款执行，且限制最多处理条数，控制耗时。

---

### 10. `review/report_builder.py`

负责生成审查报告。

核心逻辑：

| 方法 | 功能 |
| --- | --- |
| `build(task, clauses)` | 报告生成入口 |
| `_build_docx(task, clauses)` | 使用 python-docx 生成标准 `.docx` |
| `_build_html(task, clauses)` | 生成 Word 兼容的 HTML `.doc` 兜底报告 |
| `_add_info_table(document, rows)` | 向 Word 中追加两列信息表 |

报告内容：

- 合同文件、合同类型、审查时间、条款数量、综合评分、风险等级。
- 风险分布：高/中/低/无风险数量。
- 主要风险列表。
- 条款审查明细：原文、风险原因、修改建议、命中规则、法条依据。
- 低风险条款汇总表。
- 免责声明。

回退策略：

- 优先 `.docx`。
- 未安装 python-docx 或 docx 生成异常时，回退为 `.doc` HTML 文件，Word 可直接打开。

---

### 11. `services/review_service.py`

合同审查业务服务，是 API 层和底层能力之间的编排中心。

主要负责：

- 创建任务。
- 后台执行审查主流程。
- 更新任务状态、阶段、进度和错误信息。
- 保存条款审查结果。
- 生成综合评分和风险汇总。
- 提供任务列表、详情、反馈、报告下载。
- 提供 SSE 进度流。
- 校验任务访问权限。

主要方法：

| 方法 | 功能 |
| --- | --- |
| `create_task(...)` | 创建任务并返回 `task_id` |
| `run_review(task_id)` | 后台审查主流程 |
| `_update_task(...)` | 更新任务状态并提交 |
| `_merge_contract_hits(...)` | 合并合同级缺失规则为“合同整体”虚拟条款 |
| `_attach_legal_basis(...)` | 为高/中风险条款补充法条依据 |
| `_replace_clauses(...)` | 保存条款审查结果 |
| `_build_summary(...)` | 计算风险分布、评分、整体风险等级、主要风险 |
| `_can_access(...)` | 管理员可看全部，普通用户只能看自己的任务 |
| `list_tasks(...)` | 分页查询任务 |
| `get_task_detail(...)` | 查询任务详情和条款结果 |
| `update_feedback(...)` | 保存采纳/忽略反馈 |
| `get_report(...)` | 校验权限和报告文件 |
| `stream_events(...)` | SSE 进度流 |

评分规则：

```text
综合评分 = max(0, 100 - 高风险数 × 12 - 中风险数 × 5 - 低风险数 × 1)
```

整体风险等级：

```text
存在高风险 → high
否则存在中风险 → medium
否则存在低风险 → low
否则 → none
```

---

### 12. `api/review_api.py`

合同审查 REST API 层，只负责参数校验、权限依赖、响应封装。

接口清单：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/review/tasks` | 上传合同并创建审查任务 |
| GET | `/api/review/tasks` | 分页查询任务列表 |
| GET | `/api/review/tasks/{id}` | 查询任务详情与条款结果 |
| GET | `/api/review/tasks/{id}/stream` | SSE 推送审查进度 |
| GET | `/api/review/tasks/{id}/report` | 下载审查报告 |
| POST | `/api/review/clauses/{id}/feedback` | 采纳/忽略审查建议 |

创建任务参数：

| 参数 | 位置 | 说明 |
| --- | --- | --- |
| `file` | multipart/form-data | 合同文件 |
| `contract_type` | form | 合同类型编码，默认 `general` |
| `enable_legal_basis` | form | 是否同时检索法条依据，默认 `false` |

文件限制：

- 支持 `.pdf`、`.doc`、`.docx`、`.txt`、`.md`。
- 单文件不超过 20MB。
- 落盘文件名使用 UUID，避免同名覆盖。

---

## 五、前端新增文件详解

### 1. `src/api/review.js`

封装合同审查相关请求：

| 函数 | 功能 |
| --- | --- |
| `createReviewTask(...)` | 上传文件并创建任务 |
| `listReviewTasks(params)` | 查询任务列表 |
| `getReviewTask(taskId)` | 查询任务详情 |
| `submitClauseFeedback(...)` | 提交采纳/忽略反馈 |
| `downloadReviewReport(taskId)` | 下载报告 Blob |
| `streamReviewTask(...)` | 使用 fetch + ReadableStream 订阅 SSE |

---

### 2. `src/views/Review.vue`

合同审查入口页。

包含：

- 合同类型选择。
- 是否检索法条依据开关。
- 拖拽上传合同。
- 文件格式和大小校验。
- 创建任务后跳转详情页。
- 审查记录表格：文件、类型、状态、进度、风险分布、评分、时间、操作。
- 每 5 秒自动刷新任务列表。
- 报告下载。

---

### 3. `src/views/ReviewDetail.vue`

合同审查详情页。

包含：

- 任务基础信息和综合分析卡。
- 综合评分、高/中/低风险数量、条款数量。
- 主要风险标签。
- 审查进度条和当前阶段。
- 条款筛选：有风险、高风险、中风险、低风险、合同整体、全部。
- 条款风险卡片：原文、风险原因、修改建议、风险类型、命中规则、法条依据。
- 采纳/忽略建议。
- 报告下载。
- SSE 实时进度 + 轮询兜底。

---

## 六、修改文件说明

### 1. `database/mysql_db.py`

新增两张表：

#### `t_review_task`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | String(36) | 任务 ID |
| `user_id` | Integer | 所属用户 |
| `file_name` | String(255) | 原始合同文件名 |
| `file_path` | String(500) | 合同落盘路径 |
| `contract_type` | String(32) | 合同类型 |
| `status` | String(32) | 任务状态 |
| `stage` | String(64) | 当前阶段 |
| `progress` | Integer | 进度 0-100 |
| `enable_legal_basis` | Boolean | 是否检索法条依据 |
| `summary` | JSON | 审查汇总 |
| `report_path` | String(500) | 报告路径 |
| `error_msg` | String(500) | 失败原因 |
| `created_at` | DateTime | 创建时间 |
| `updated_at` | DateTime | 更新时间 |

#### `t_review_clause`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | Integer | 主键 |
| `task_id` | String(36) | 所属任务 |
| `clause_index` | Integer | 条款序号，-1 表示合同整体 |
| `clause_no` | String(64) | 条款编号 |
| `clause_type` | String(32) | 条款类型 |
| `title` | String(200) | 条款标题 |
| `content` | LONGTEXT | 条款原文 |
| `risk_level` | String(16) | 风险等级 |
| `risk_types` | JSON | 风险类型列表 |
| `reason` | LONGTEXT | 风险原因 |
| `suggestion` | LONGTEXT | 修改建议 |
| `legal_basis` | JSON | 法条依据 |
| `rule_hits` | JSON | 命中规则 |
| `accepted` | String(16) | pending/accepted/ignored |
| `feedback` | String(500) | 用户反馈 |
| `created_at` | DateTime | 创建时间 |

启动时 `init_tables()` 会自动创建新表。

---

### 2. `main.py`

- 导入 `review_router`。
- 注册合同审查路由：`/api/review/*`。

---

### 3. `utils/config.py`

新增合同审查配置：

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `REVIEW_UPLOAD_DIR` | `tmp_review` | 合同上传目录 |
| `REVIEW_REPORT_DIR` | `review_reports` | 报告输出目录 |
| `REVIEW_MAX_CLAUSES` | `80` | 单份合同最多处理条款数 |
| `REVIEW_BATCH_SIZE` | `5` | 每次 LLM 判定的条款数 |
| `REVIEW_ENABLE_LEGAL_BASIS` | `false` | 是否默认检索法条 |
| `REVIEW_LEGAL_BASIS_TOP_N` | `3` | 每条风险条款返回的法条数 |
| `REVIEW_LEGAL_BASIS_MAX_CLAUSES` | `6` | 最多补充法条的条款数 |

---

### 4. `src/router/index.js`

新增两个需要登录的路由：

- `/review`：合同审查列表页。
- `/review/:id`：合同审查详情页。

---

### 5. `src/views/Chat.vue`

顶部导航新增“合同审查”按钮，普通用户和管理员都可以进入。

---

### 6. `src/views/Admin.vue`

顶部导航新增“合同审查”按钮，方便管理员上传法律文档后直接进入审查模块。

---

## 七、SSE 事件说明

`GET /api/review/tasks/{id}/stream` 返回 `text/event-stream`。

| 事件 | 数据 | 说明 |
| --- | --- | --- |
| `status` | `{task_id,status,stage,progress,error_msg,summary}` | 任务状态或进度变化 |
| `done` | `{task_id}` | 审查完成 |
| `error` | `{message}` | 审查失败或任务不存在 |

前端同时保留轮询兜底：即使 SSE 断开，详情页仍会每 3 秒查询一次任务状态。

---

## 八、运行与体验步骤

1. 启动 MySQL、Redis，以及原有的 ES/Chroma 环境（法条检索可选）。
2. 启动后端：

```bash
cd law_assistant
python main.py
```

启动时会自动创建 `t_review_task`、`t_review_clause`。

3. 可选安装 python-docx，用于导出标准 `.docx`：

```bash
pip install python-docx
```

未安装时报告会回退为 Word 兼容的 `.doc` HTML 文件。

4. 启动前端：

```bash
cd law_assistant_front
npm run serve
```

5. 登录后从顶部导航进入“合同审查”。
6. 选择合同类型，上传合同，点击“开始审查”。
7. 在详情页查看进度、条款风险、修改建议和法条依据。
8. 对建议进行采纳/忽略，或下载审查报告。

---

## 九、验证记录

本次已完成：

- 所有新增和修改 Python 文件通过 `py_compile` 语法检查。
- `contract_rules.json` 通过 JSON 解析校验。
- 使用模拟合同验证 docx 解析、条款切分、表格识别。
- 使用模拟合同验证 35 条规则在多合同类型下的命中情况。
- 验证结构化报告 HTML 兜底生成。
- 前端新增 JS 和 Vue script 通过 `node --check` 语法检查。

未完成：

- 当前 WSL 环境缺少项目 Python 依赖，未实际启动 FastAPI 做完整联调。
- 未接真实合同和真实 LLM 做效果评估。

建议在 Windows 完整环境启动后，先跑 5 到 10 份真实合同，观察规则误报和 LLM 判定质量，再调整规则阈值和提示词。

---

## 十、已知限制与下一步

当前 MVP 的限制：

- 审查任务使用 FastAPI `BackgroundTasks`，服务重启后运行中的任务不会自动恢复。
- 超长合同会按 `REVIEW_MAX_CLAUSES` 截断，截断前不会提示用户。
- 规则引擎基于关键词和正则，复杂表述仍可能误报或漏报。
- LLM 判定质量和速度依赖模型配置，条款较多时耗时较长。
- 法条检索依赖原有 ES/Chroma 和法律知识库，未建库时不会返回依据。
- 暂未提供审查规则在线配置页面，规则修改需要编辑 JSON。
- 暂未建立标准评测集，缺少风险召回率、准确率等量化指标。

建议下一步：

1. 建立 30 到 50 份合同的人工标注评测集，统计条款分类准确率、风险召回率和法条引用准确率。
2. 将 `BackgroundTasks` 替换为 Celery/ARQ，实现任务重试、失败恢复和并发控制。
3. 增加规则管理页面，支持不同合同类型配置不同规则集。
4. 增加报告模板配置和 PDF 导出。
5. 支持合同版本对比和修改建议 Diff。
6. 将法条引用改为“只允许引用检索结果”，并增加引用校验与展示。
