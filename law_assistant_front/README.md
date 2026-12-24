# law_assistant_front

基于 FastAPI 后端 `law_assistant` 接口的法律智能助手前端项目。

## 技术栈

- Vue CLI 3.x（`@vue/cli-service`）+ Vue 2
- Element UI
- Axios（普通请求 + SSE 流式解析）
- vue-router 3（导航守卫）
- marked + highlight.js（Markdown 渲染与代码高亮）
- Vuex（token 状态管理）

## 功能

1. **三种登录方式**：用户名密码登录、邮箱验证码登录；用户名为 `admin` 时即管理员登录。
2. **Token 缓存**：登录成功后 token 与用户名保存在 localStorage（Vuex 同步），axios 请求拦截器统一携带 `Authorization: Bearer <token>`，登录相关接口除外。
3. **导航守卫**：绕过登录页直接访问其他页面时自动跳转登录页；管理员页面 `/admin` 仅 `admin` 用户可访问。
4. **文档上传（管理员页）**：`/admin` 页面对接 `POST /api/admin/upload`，支持选择是否重建向量 / BM25 / 知识图谱索引。
5. **SSE 流式输出**：对接 `GET /api/chat/ask`，解析 `strategy / todos / tool_start / tool_end / answer / done / error` 事件，实现打字机效果，支持停止生成。
6. **Markdown 渲染 + 代码高亮**：使用 marked 渲染、highlight.js 高亮，展示策略分析、任务进度与引用文档。
7. **多轮对话历史**：保留会话记录，支持清空对话。

## 快速开始

```bash
# 安装依赖
npm install

# 开发环境运行（默认端口 8080，/api 代理到 http://localhost:8088）
npm run serve

# 生产构建
npm run build
```

## 后端接口

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| POST | `/api/auth/login` | 用户名密码登录 | 无 |
| GET | `/api/auth/vcode?email=` | 发送邮箱验证码 | 无 |
| POST | `/api/auth/login/email` | 邮箱验证码登录 | 无 |
| GET | `/api/chat/ask?query=` | SSE 流式问答 | Bearer Token |
| POST | `/api/admin/upload` | 文档上传 | 无 |

## 目录结构

```
law_assistant_front/
├── public/
│   └── index.html
├── src/
│   ├── api/
│   │   ├── request.js     # axios 实例 + 拦截器（携带 token / 统一错误处理）
│   │   ├── auth.js        # 登录相关接口
│   │   ├── chat.js        # SSE 流式问答
│   │   └── upload.js      # 文档上传
│   ├── router/index.js    # 路由 + 导航守卫
│   ├── store/index.js     # Vuex（token / username）
│   ├── utils/
│   │   ├── auth.js        # token 缓存读写、jwt 解析
│   │   └── sse.js         # SSE 增量解析器
│   └── views/
│       ├── Login.vue      # 登录页（用户名 / 邮箱 / 管理员）
│       ├── Chat.vue       # 对话页（打字机 + Markdown）
│       └── Admin.vue      # 文档上传管理页
├── vue.config.js
└── package.json
```

## 注意事项

- 开发环境代理目标为 `http://localhost:8088`，如需修改请编辑 `vue.config.js` 中的 `devServer.proxy`。
- 生产环境接口地址可通过环境变量 `VUE_APP_BASE_API` 指定（默认 `/api`）。
