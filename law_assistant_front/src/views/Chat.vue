<template>
  <div class="chat-page">
    <!-- 顶部导航栏 -->
    <div class="chat-header">
      <div class="chat-title">
        <span class="chat-logo">⚖</span>
        <span>法律智能助手</span>
      </div>
      <div class="chat-actions">
        <!-- 从法律咨询页进入合同智能审查 -->
        <el-button
          type="text"
          icon="el-icon-document-checked"
          class="review-btn"
          @click="$router.push('/review')"
        >
          合同审查
        </el-button>
        <el-button
          v-if="isAdmin"
          type="text"
          icon="el-icon-upload2"
          class="admin-btn"
          @click="$router.push('/admin')"
        >
          文档管理
        </el-button>
        <el-dropdown @command="handleCommand">
          <span class="user-dropdown">
            <i class="el-icon-user-solid"></i> {{ username }}
            <i class="el-icon-arrow-down el-icon--right"></i>
          </span>
          <el-dropdown-menu slot="dropdown">
            <el-dropdown-item command="clear" icon="el-icon-delete">清空对话</el-dropdown-item>
            <el-dropdown-item command="logout" icon="el-icon-switch-button" divided>退出登录</el-dropdown-item>
          </el-dropdown-menu>
        </el-dropdown>
      </div>
    </div>

    <!-- 对话主体 -->
    <div class="chat-body" ref="chatBody">
      <!-- 空状态 -->
      <div v-if="!messages.length" class="chat-empty">
        <div class="empty-icon">⚖</div>
        <div class="empty-tip">请输入您的法律问题，开始智能咨询</div>
        <div class="empty-examples">
          <el-tag
            v-for="q in exampleQuestions"
            :key="q"
            class="example-tag"
            :hit="true"
            @click="input = q"
          >
            {{ q }}
          </el-tag>
        </div>
      </div>

      <!-- 消息列表（多轮历史） -->
      <div
        v-for="(msg, idx) in messages"
        :key="idx"
        class="message-row"
        :class="msg.role"
      >
        <div class="message-avatar">
          <el-avatar :size="36" class="avatar">
            {{ msg.role === 'user' ? '我' : 'AI' }}
          </el-avatar>
        </div>

        <div class="message-body">
          <!-- 用户消息 -->
          <div v-if="msg.role === 'user'" class="bubble bubble-user">
            {{ msg.content }}
          </div>

          <!-- 助手消息 -->
          <div v-else class="bubble bubble-assistant">
            <!-- 策略分析 -->
            <div
              v-if="msg.strategy && Object.keys(msg.strategy).length"
              class="strategy-box"
            >
              <el-collapse>
                <el-collapse-item title="策略分析" name="strategy">
                  <pre class="strategy-pre">{{ formatStrategy(msg.strategy) }}</pre>
                </el-collapse-item>
              </el-collapse>
            </div>

            <!-- 任务进度 -->
            <div v-if="msg.todos.length" class="todos-box">
              <div class="todos-title">任务进度</div>
              <div v-for="(t, ti) in msg.todos" :key="ti" class="todo-item">
                <el-tag size="mini" :type="todoTagType(t.status)">{{ t.status || 'todo' }}</el-tag>
                <span class="todo-content">{{ t.content }}</span>
              </div>
            </div>

            <!-- 思考中 -->
            <div v-if="msg.status === 'thinking'" class="thinking">
              <span>正在思考</span>
              <span class="dots"><i></i><i></i><i></i></span>
            </div>

            <!-- markdown 渲染的答案 -->
            <div v-if="msg.html" class="markdown-body" v-html="msg.html"></div>

            <!-- 打字机光标 -->
            <span v-if="msg.status === 'streaming'" class="cursor">▍</span>

            <!-- 引用文档 -->
            <div v-if="msg.references.length" class="refs-box">
              <el-collapse>
                <el-collapse-item :title="'引用文档（' + msg.references.length + '）'" name="refs">
                  <div v-for="(r, ri) in msg.references" :key="ri" class="ref-item">
                    <div class="ref-source">
                      <i class="el-icon-document"></i>
                      {{ r.source || '未知来源' }}
                    </div>
                    <div class="ref-snippet">{{ r.snippet }}</div>
                  </div>
                </el-collapse-item>
              </el-collapse>
            </div>

            <!-- 错误提示 -->
            <div v-if="msg.status === 'error'" class="error-box">
              <el-alert :title="msg.errorMsg || '服务异常'" type="error" :closable="false" show-icon />
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 底部输入栏 -->
    <div class="chat-input-bar">
      <div class="chat-input-wrap">
        <el-input
          v-model="input"
          type="textarea"
          :rows="2"
          resize="none"
          maxlength="2000"
          placeholder="请输入您的法律问题，Enter 发送，Shift+Enter 换行"
          @keydown.native="handleKeydown"
        />
        <div class="input-buttons">
          <el-button
            v-if="streaming"
            type="danger"
            round
            icon="el-icon-video-pause"
            @click="stopStream"
          >
            停止生成
          </el-button>
          <el-button
            v-else
            type="primary"
            round
            icon="el-icon-position"
            :loading="sending"
            :disabled="sending || !input.trim()"
            @click="sendMessage"
          >
            发 送
          </el-button>
        </div>
        <div class="stream-status" v-if="streamStatus">
          <el-tag size="mini" :type="statusTagType" effect="light">
            {{ statusText }}
          </el-tag>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import marked from 'marked'
import hljs from 'highlight.js'
import { chatAsk, createSSEParser } from '@/api/chat'

marked.setOptions({
  breaks: true,
  gfm: true,
  highlight(code, lang) {
    if (lang && hljs.getLanguage(lang)) {
      try {
        return hljs.highlight(code, { language: lang }).value
      } catch (e) {
        /* ignore */
      }
    }
    try {
      return hljs.highlightAuto(code).value
    } catch (e) {
      return code
    }
  }
})

const TYPE_SPEED = 16
const CHARS_PER_TICK = 4

// 生成会话ID：同一页面生命周期内保持不变，清空对话后更换
function createSessionId() {
  if (window.crypto && typeof window.crypto.randomUUID === 'function') {
    return window.crypto.randomUUID()
  }
  return 's-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 12)
}

export default {
  name: 'Chat',
  data() {
    return {
      sessionId: createSessionId(),
      input: '',
      sending: false,
      streaming: false,
      messages: [],
      currentIndex: -1,
      current: null,
      answerBuffer: '',
      drainTimer: null,
      renderTimer: null,
      cancelRequest: null,
      streamStatus: '',
      finishWhenDrained: false,
      exampleQuestions: [
        '劳动争议应该如何维权？',
        '民间借贷利息如何计算？',
        '合同纠纷起诉需要哪些材料？'
      ]
    }
  },
  computed: {
    username() {
      return this.$store.getters.username
    },
    isAdmin() {
      return this.$store.getters.isAdmin
    },
    statusText() {
      const map = {
        connecting: '正在连接服务器...',
        connected: '已连接，等待数据...',
        receiving: '正在接收流式输出...',
        closed: '输出完成',
        error: '连接失败',
        stopped: '已停止生成',
        unauthorized: '登录已过期'
      }
      return map[this.streamStatus] || this.streamStatus
    },
    statusTagType() {
      const map = {
        connecting: 'info',
        connected: 'warning',
        receiving: 'success',
        closed: 'success',
        error: 'danger',
        stopped: 'info',
        unauthorized: 'danger'
      }
      return map[this.streamStatus] || 'info'
    }
  },
  methods: {
    // 发送消息
    sendMessage() {
      const query = this.input.trim()
      if (!query || this.sending || this.streaming) return
      this.input = ''

      this.messages.push({ role: 'user', content: query })
      this.messages.push({
        role: 'assistant',
        content: '',
        html: '',
        status: 'thinking',
        strategy: null,
        todos: [],
        references: [],
        errorMsg: ''
      })
      this.currentIndex = this.messages.length - 1
      this.current = this.messages[this.currentIndex]
      this.answerBuffer = ''
      this.finishWhenDrained = false
      this.sending = true
      this.streamStatus = 'connecting'
      this.scrollToBottom()

      this.startStream(query)
    },

    // 发起 SSE 流式请求
    startStream(query) {
      this.streaming = true
      console.log('[SSE] 发起请求 query =', query)

      const parser = createSSEParser({
        strategy: data => {
          this.current.strategy = data || null
        },
        todos: data => {
          this.current.todos = data || []
        },
        tool_start: data => {
          console.log('[SSE] tool_start', data)
        },
        tool_end: data => {
          console.log('[SSE] tool_end', data)
        },
        answer: data => {
          this.handleAnswer(data)
        },
        done: data => {
          console.log('[SSE] done', data)
          this.handleDone(data)
        },
        error: data => {
          this.current.status = 'error'
          this.current.errorMsg = (data && data.message) || '服务执行异常'
          this.finishStreaming()
        }
      })

      const { cancel } = chatAsk(query, parser, {
        onStatus: s => {
          console.log('[SSE] status =', s)
          this.streamStatus = s
        },
        onUnauthorized: () => {
          this.$message.error('登录已过期，请重新登录')
          this.$store.commit('CLEAR')
          this.$router.replace('/login')
        },
        onError: err => {
          console.error('[SSE] error =', err)
          if (this.current && this.current.status !== 'done') {
            this.current.status = 'error'
            this.current.errorMsg =
              (err.response && err.response.data && (err.response.data.detail || err.response.data.msg)) ||
              err.message ||
              '网络异常'
            this.finishStreaming()
          }
        }
      }, this.sessionId)
      this.cancelRequest = cancel
    },

    // 收到 answer 增量文本，进入打字机缓冲
    handleAnswer(chunk) {
      if (this.current.status === 'thinking') {
        this.current.status = 'streaming'
      }
      if (chunk) {
        this.answerBuffer += chunk
      }
      if (!this.drainTimer) {
        this.drain()
      }
    },

    // 打字机效果：逐字符吐出缓冲内容
    drain() {
      this.drainTimer = setTimeout(() => {
        if (this.answerBuffer.length === 0) {
          this.drainTimer = null
          // 缓冲已吐完，若 done 已到达则收尾
          if (this.finishWhenDrained) {
            this.finishWhenDrained = false
            this.finishStreaming()
          }
          return
        }
        const take = Math.min(CHARS_PER_TICK, this.answerBuffer.length)
        this.current.content += this.answerBuffer.slice(0, take)
        this.answerBuffer = this.answerBuffer.slice(take)
        this.scheduleRender()
        this.scrollToBottom()
        this.drain()
      }, TYPE_SPEED)
    },

    // 节流渲染 markdown，避免逐字符全量渲染
    scheduleRender() {
      if (this.renderTimer) return
      this.renderTimer = setTimeout(() => {
        this.renderTimer = null
        if (this.current) {
          this.current.html = this.renderMarkdown(this.current.content)
        }
      }, 40)
    },

    renderMarkdown(text) {
      try {
        return marked(text || '')
      } catch (e) {
        return text || ''
      }
    },

    // SSE done 事件
    handleDone(payload) {
      this.current.status = 'done'
      this.current.todos = (payload && payload.todos) || []
      this.current.references = (payload && payload.references) || []
      this.streamStatus = 'closed'
      // 若打字机缓冲还有内容未输出，等输出完成后再收尾，避免答案丢失
      if (this.answerBuffer.length > 0 || this.drainTimer) {
        this.finishWhenDrained = true
      } else {
        this.finishStreaming()
      }
    },

    // 结束流式状态
    finishStreaming() {
      this.streaming = false
      this.sending = false
      this.finishWhenDrained = false
      if (this.drainTimer) {
        clearTimeout(this.drainTimer)
        this.drainTimer = null
      }
      if (this.renderTimer) {
        clearTimeout(this.renderTimer)
        this.renderTimer = null
      }
      if (this.current) {
        // 兜底：确保打字机缓冲中的剩余内容不丢失
        if (this.answerBuffer.length > 0) {
          this.current.content += this.answerBuffer
          this.answerBuffer = ''
        }
        this.current.html = this.renderMarkdown(this.current.content)
        if (this.current.status === 'streaming' || this.current.status === 'thinking') {
          this.current.status = 'done'
        }
      }
      this.cancelRequest = null
      this.scrollToBottom()
    },

    // 停止生成
    stopStream() {
      if (this.cancelRequest) {
        this.cancelRequest()
      }
      this.cancelRequest = null
      this.finishStreaming()
    },

    formatStrategy(strategy) {
      try {
        return JSON.stringify(strategy, null, 2)
      } catch (e) {
        return String(strategy || '')
      }
    },

    todoTagType(status) {
      const s = String(status || '').toLowerCase()
      if (['done', 'completed', 'success'].includes(s)) return 'success'
      if (['running', 'processing', 'doing', 'in_progress'].includes(s)) return 'warning'
      if (['failed', 'error'].includes(s)) return 'danger'
      return 'info'
    },

    scrollToBottom() {
      this.$nextTick(() => {
        const el = this.$refs.chatBody
        if (el) el.scrollTop = el.scrollHeight
      })
    },

    handleKeydown(e) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault()
        this.sendMessage()
      }
    },

    handleCommand(cmd) {
      if (cmd === 'clear') {
        if (this.streaming || this.sending) {
          this.stopStream()
        }
        this.messages = []
        this.answerBuffer = ''
        this.finishWhenDrained = false
        this.current = null
        this.currentIndex = -1
        this.streamStatus = ''
        // 换新会话 ID：后端旧上下文不再参与下一轮，旧记录按 TTL 过期
        this.sessionId = createSessionId()
      } else if (cmd === 'logout') {
        this.logout()
      }
    },

    logout() {
      this.$store.commit('CLEAR')
      this.$router.replace('/login')
    }
  },
  beforeDestroy() {
    if (this.cancelRequest) this.cancelRequest()
    if (this.drainTimer) clearTimeout(this.drainTimer)
    if (this.renderTimer) clearTimeout(this.renderTimer)
  }
}
</script>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #f0f2f5;
}

/* ========== 头部 ========== */
.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 56px;
  padding: 0 20px;
  background: #1f3a5f;
  color: #fff;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  flex-shrink: 0;
}

.chat-title {
  display: flex;
  align-items: center;
  font-size: 17px;
  font-weight: 600;
}

.chat-logo {
  margin-right: 8px;
  font-size: 20px;
}

.chat-actions {
  display: flex;
  align-items: center;
}

.admin-btn,
.review-btn {
  color: #ffd04b;
  margin-right: 16px;
  font-size: 14px;
}

.user-dropdown {
  cursor: pointer;
  color: #fff;
  outline: none;
}

/* ========== 对话主体 ========== */
.chat-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px 0;
}

.chat-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: #909399;
}

.empty-icon {
  font-size: 56px;
  color: #1f3a5f;
}

.empty-tip {
  margin-top: 16px;
  font-size: 16px;
}

.empty-examples {
  margin-top: 24px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.example-tag {
  cursor: pointer;
  font-size: 13px;
}

.message-row {
  display: flex;
  margin: 16px auto;
  max-width: 860px;
  padding: 0 20px;
}

.message-row.user {
  justify-content: flex-end;
}

.message-avatar {
  flex-shrink: 0;
  margin-right: 10px;
}

.message-row.user .message-avatar {
  margin-right: 0;
  margin-left: 10px;
  order: 2;
}

.avatar {
  background: #2d6a9f;
  color: #fff;
  font-size: 14px;
}

.message-row.user .avatar {
  background: #f56c6c;
}

.message-body {
  max-width: 78%;
}

.bubble {
  border-radius: 8px;
  padding: 12px 16px;
  line-height: 1.7;
  word-break: break-word;
  font-size: 14px;
}

.bubble-user {
  background: #2d6a9f;
  color: #fff;
  border-top-right-radius: 2px;
}

.bubble-assistant {
  background: #fff;
  border: 1px solid #ebeef5;
  border-top-left-radius: 2px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
  min-width: 120px;
}

/* ========== 助手消息内部 ========== */
.strategy-box {
  margin-bottom: 10px;
}

.strategy-pre {
  margin: 0;
  font-size: 12px;
  background: #f7f8fa;
  padding: 10px;
  border-radius: 4px;
  overflow-x: auto;
  color: #606266;
}

.todos-box {
  margin-bottom: 10px;
}

.todos-title {
  font-size: 12px;
  color: #909399;
  margin-bottom: 6px;
}

.todo-item {
  display: flex;
  align-items: center;
  margin-bottom: 4px;
  font-size: 13px;
}

.todo-content {
  margin-left: 8px;
}

.thinking {
  display: flex;
  align-items: center;
  color: #909399;
  font-size: 13px;
}

.dots {
  display: inline-flex;
  margin-left: 4px;
}

.dots i {
  width: 4px;
  height: 4px;
  margin: 0 2px;
  border-radius: 50%;
  background: #909399;
  animation: dot-blink 1.2s infinite;
}

.dots i:nth-child(2) {
  animation-delay: 0.2s;
}

.dots i:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes dot-blink {
  0%, 60%, 100% { opacity: 0.2; }
  30% { opacity: 1; }
}

.cursor {
  color: #1f3a5f;
  animation: blink 1s infinite;
}

@keyframes blink {
  0%, 50% { opacity: 1; }
  50.01%, 100% { opacity: 0; }
}

.refs-box {
  margin-top: 12px;
  border-top: 1px dashed #e4e7ed;
  padding-top: 8px;
}

.ref-item {
  margin-bottom: 8px;
}

.ref-source {
  font-size: 12px;
  color: #2d6a9f;
  margin-bottom: 2px;
}

.ref-snippet {
  font-size: 12px;
  color: #909399;
  background: #f7f8fa;
  padding: 6px 8px;
  border-radius: 4px;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.error-box {
  margin-top: 4px;
}

/* markdown 正文样式 */
.markdown-body {
  font-size: 14px;
  line-height: 1.75;
}

.markdown-body >>> pre {
  background: #f6f8fa;
  padding: 12px;
  border-radius: 6px;
  overflow-x: auto;
  line-height: 1.5;
}

.markdown-body >>> code {
  font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
  font-size: 13px;
}

.markdown-body >>> :not(pre) > code {
  background: #f6f8fa;
  color: #c7254e;
  padding: 2px 4px;
  border-radius: 3px;
}

.markdown-body >>> blockquote {
  margin: 8px 0;
  padding: 4px 12px;
  border-left: 4px solid #2d6a9f;
  background: #f7f8fa;
  color: #606266;
}

.markdown-body >>> table {
  border-collapse: collapse;
  margin: 10px 0;
}

.markdown-body >>> th,
.markdown-body >>> td {
  border: 1px solid #dcdfe6;
  padding: 6px 12px;
}

.markdown-body >>> th {
  background: #f5f7fa;
}

.markdown-body >>> img {
  max-width: 100%;
}

/* ========== 底部输入 ========== */
.chat-input-bar {
  flex-shrink: 0;
  padding: 12px 20px 16px;
  background: #fff;
  border-top: 1px solid #e4e7ed;
}

.chat-input-wrap {
  max-width: 860px;
  margin: 0 auto;
}

.input-buttons {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}

.stream-status {
  margin-top: 6px;
  text-align: right;
  min-height: 20px;
}
</style>
