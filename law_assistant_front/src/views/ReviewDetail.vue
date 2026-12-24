<template>
  <div class="detail-page">
    <div class="detail-header">
      <div class="detail-title">
        <span class="detail-logo">⚖</span>
        <span>合同审查详情</span>
      </div>
      <div class="detail-actions">
        <el-button type="text" icon="el-icon-back" class="nav-btn" @click="$router.push('/review')">
          返回列表
        </el-button>
        <el-button type="text" icon="el-icon-chat-dot-round" class="nav-btn" @click="$router.push('/chat')">
          法律咨询
        </el-button>
      </div>
    </div>

    <div class="detail-body" v-loading="loading">
      <template v-if="task">
        <el-card class="summary-card" shadow="never">
          <div class="summary-head">
            <div>
              <div class="file-name">{{ task.file_name }}</div>
              <div class="file-meta">
                {{ task.contract_type_label || contractTypeLabel(task.contract_type) }}
                <span class="divider">·</span>
                {{ task.created_at }}
              </div>
            </div>
            <div class="summary-actions">
              <el-tag :type="statusTagType(task.status)" effect="dark">
                {{ statusLabel(task.status) }}
              </el-tag>
              <el-button
                type="primary"
                size="small"
                icon="el-icon-download"
                :disabled="task.status !== 'done' || !task.report_path"
                @click="downloadReport"
              >
                下载审查报告
              </el-button>
            </div>
          </div>

          <div v-if="task.status !== 'done' && task.status !== 'failed'" class="running-box">
            <div class="running-text">
              <span>{{ task.stage || '正在审查' }}</span>
              <span class="muted">{{ streamStatusText }}</span>
            </div>
            <el-progress :percentage="task.progress || 0" :stroke-width="10" />
          </div>

          <el-alert
            v-if="task.status === 'failed'"
            :title="task.error_msg || '审查失败'"
            type="error"
            :closable="false"
            show-icon
          />

          <div v-if="task.summary" class="summary-grid">
            <div class="summary-item">
              <div class="summary-value score">{{ task.summary.score }}</div>
              <div class="summary-label">综合评分</div>
            </div>
            <div class="summary-item">
              <div class="summary-value high">{{ riskCount('high') }}</div>
              <div class="summary-label">高风险</div>
            </div>
            <div class="summary-item">
              <div class="summary-value medium">{{ riskCount('medium') }}</div>
              <div class="summary-label">中风险</div>
            </div>
            <div class="summary-item">
              <div class="summary-value low">{{ riskCount('low') }}</div>
              <div class="summary-label">低风险</div>
            </div>
            <div class="summary-item">
              <div class="summary-value">{{ task.summary.total }}</div>
              <div class="summary-label">条款数量</div>
            </div>
          </div>

          <div v-if="topRisks.length" class="top-risks">
            <span class="top-title">主要风险：</span>
            <el-tag
              v-for="risk in topRisks"
              :key="risk"
              size="mini"
              type="warning"
              effect="plain"
              class="top-tag"
            >
              {{ risk }}
            </el-tag>
          </div>
        </el-card>

        <el-card v-if="task.status === 'done'" class="clause-card" shadow="never">
          <div slot="header" class="card-header">
            <span class="card-title">条款审查结果</span>
            <el-radio-group v-model="filter" size="mini">
              <el-radio-button label="risk">有风险</el-radio-button>
              <el-radio-button label="high">高风险</el-radio-button>
              <el-radio-button label="medium">中风险</el-radio-button>
              <el-radio-button label="low">低风险</el-radio-button>
              <el-radio-button label="contract">合同整体</el-radio-button>
              <el-radio-button label="all">全部</el-radio-button>
            </el-radio-group>
          </div>

          <div v-if="!visibleClauses.length" class="empty-result">
            当前筛选条件下没有条款
          </div>

          <div
            v-for="clause in visibleClauses"
            :key="clause.id"
            class="clause-item"
            :class="'risk-' + clause.risk_level"
          >
            <div class="clause-head">
              <div class="clause-title-line">
                <span class="clause-no">{{ clause.clause_no || '合同整体' }}</span>
                <span class="clause-title">{{ clause.title }}</span>
                <el-tag size="mini" effect="plain">{{ clauseTypeLabel(clause.clause_type) }}</el-tag>
                <el-tag size="mini" :type="riskTagType(clause.risk_level)" effect="dark">
                  {{ riskLabel(clause.risk_level) }}
                </el-tag>
                <el-tag v-if="clause.accepted === 'accepted'" size="mini" type="success">已采纳</el-tag>
                <el-tag v-if="clause.accepted === 'ignored'" size="mini" type="info">已忽略</el-tag>
              </div>
            </div>

            <div class="clause-section">
              <div class="section-label">条款原文</div>
              <pre class="clause-content">{{ clause.content }}</pre>
            </div>

            <div v-if="clause.reason" class="clause-section">
              <div class="section-label">风险原因</div>
              <div class="section-text">{{ clause.reason }}</div>
            </div>

            <div v-if="clause.suggestion" class="clause-section">
              <div class="section-label">修改建议</div>
              <div class="section-text suggestion">{{ clause.suggestion }}</div>
            </div>

            <div v-if="clause.risk_types && clause.risk_types.length" class="clause-section">
              <div class="section-label">风险类型</div>
              <div>
                <el-tag
                  v-for="riskType in clause.risk_types"
                  :key="riskType"
                  size="mini"
                  type="danger"
                  effect="plain"
                  class="mini-tag"
                >
                  {{ riskType }}
                </el-tag>
              </div>
            </div>

            <div v-if="clause.rule_hits && clause.rule_hits.length" class="clause-section">
              <div class="section-label">命中规则</div>
              <div>
                <el-tag
                  v-for="hit in clause.rule_hits"
                  :key="hit.code"
                  size="mini"
                  :type="riskTagType(hit.severity)"
                  effect="plain"
                  class="mini-tag"
                >
                  {{ hit.name }}
                </el-tag>
              </div>
            </div>

            <div v-if="clause.legal_basis && clause.legal_basis.length" class="clause-section">
              <div class="section-label">法条依据</div>
              <div
                v-for="(basis, index) in clause.legal_basis"
                :key="index"
                class="legal-basis"
              >
                <div class="basis-source">{{ basis.source }}</div>
                <div class="basis-snippet">{{ basis.snippet }}</div>
              </div>
            </div>

            <div class="feedback-row">
              <el-button
                size="mini"
                type="success"
                plain
                icon="el-icon-check"
                :disabled="clause.accepted === 'accepted'"
                @click="feedback(clause, 'accepted')"
              >
                采纳建议
              </el-button>
              <el-button
                size="mini"
                type="info"
                plain
                icon="el-icon-close"
                :disabled="clause.accepted === 'ignored'"
                @click="feedback(clause, 'ignored')"
              >
                忽略
              </el-button>
            </div>
          </div>
        </el-card>
      </template>

      <el-empty v-else-if="!loading" description="审查任务不存在" />
    </div>
  </div>
</template>

<script>
import {
  createSSEParser,
  downloadReviewReport,
  getReviewTask,
  streamReviewTask,
  submitClauseFeedback
} from '@/api/review'

// 条款展示排序：高风险优先，无风险最后
const RISK_ORDER = { high: 0, medium: 1, low: 2, none: 3 }

// 与后端 review/constants.py 中的条款类型保持一致
const CLAUSE_TYPE_MAP = {
  parties: '主体与资格',
  subject: '标的与范围',
  price: '价款与支付',
  delivery: '交付与验收',
  warranty: '质量与保证',
  liability: '违约责任',
  termination: '解除与终止',
  dispute: '争议解决',
  confidentiality: '保密义务',
  ip: '知识产权',
  force_majeure: '不可抗力',
  other: '其他条款'
}

// 合同类型展示文案
const CONTRACT_TYPE_MAP = {
  general: '通用合同',
  lease: '租赁合同',
  sale: '买卖合同',
  labor: '劳动合同',
  service: '服务合同',
  loan: '借款合同'
}

export default {
  name: 'ReviewDetail',
  data() {
    return {
      taskId: '',
      task: null,
      loading: true,
      // risk 表示只展示有风险条款，all 展示全部
      filter: 'risk',
      streamStatus: '',
      cancelRequest: null,
      // SSE 失败时用轮询兜底
      pollTimer: null
    }
  },
  computed: {
    // 按风险筛选并排序后的条款列表
    visibleClauses() {
      if (!this.task || !this.task.clauses) return []
      let clauses = this.task.clauses
      if (this.filter === 'risk') {
        clauses = clauses.filter(item => item.risk_level !== 'none')
      } else if (this.filter === 'contract') {
        clauses = clauses.filter(item => item.clause_index === -1)
      } else if (this.filter !== 'all') {
        clauses = clauses.filter(item => item.risk_level === this.filter)
      }
      return clauses.slice().sort((left, right) => {
        const leftOrder = RISK_ORDER[left.risk_level] === undefined ? 3 : RISK_ORDER[left.risk_level]
        const rightOrder = RISK_ORDER[right.risk_level] === undefined ? 3 : RISK_ORDER[right.risk_level]
        return leftOrder - rightOrder || left.clause_index - right.clause_index
      })
    },
    topRisks() {
      return (this.task && this.task.summary && this.task.summary.top_risks) || []
    },
    streamStatusText() {
      const map = {
        connecting: '连接进度...',
        connected: '已连接',
        receiving: '实时同步中',
        closed: '进度同步完成',
        stopped: '已停止同步',
        error: '进度同步失败，正在轮询',
        unauthorized: '登录已过期'
      }
      return map[this.streamStatus] || ''
    }
  },
  mounted() {
    this.taskId = this.$route.params.id
    // 首次加载详情，同时建立 SSE 进度流和轮询兜底
    this.fetchDetail(true)
    this.startStream()
    this.startPolling()
  },
  beforeDestroy() {
    this.stopStream()
    this.stopPolling()
  },
  methods: {
    fetchDetail(showLoading) {
      if (!this.taskId) return
      if (showLoading) this.loading = true
      getReviewTask(this.taskId)
        .then(res => {
          this.task = res.data
          if (this.task && (this.task.status === 'done' || this.task.status === 'failed')) {
            this.stopPolling()
          }
        })
        .catch(() => {})
        .finally(() => {
          if (showLoading) this.loading = false
        })
    },
    // 建立 SSE 连接，实时更新任务阶段和进度
    startStream() {
      const parser = createSSEParser({
        status: data => {
          if (!data || !this.task) return
          this.task.status = data.status
          this.task.stage = data.stage
          this.task.progress = data.progress
          this.task.error_msg = data.error_msg
          if (data.summary) this.task.summary = data.summary
          if (data.status === 'done' || data.status === 'failed') {
            this.fetchDetail(false)
          }
        },
        done: () => {
          this.fetchDetail(false)
          this.stopPolling()
        },
        error: data => {
          this.$message.error((data && data.message) || '审查失败')
          this.fetchDetail(false)
        }
      })

      const result = streamReviewTask(this.taskId, parser, {
        onStatus: status => {
          this.streamStatus = status
        },
        onUnauthorized: () => {
          this.$message.error('登录已过期，请重新登录')
          this.$store.commit('CLEAR')
          this.$router.replace('/login')
        },
        onError: () => {
          this.startPolling()
        }
      })
      this.cancelRequest = result.cancel
    },
    stopStream() {
      if (this.cancelRequest) {
        this.cancelRequest()
        this.cancelRequest = null
      }
    },
    // 轮询兜底：SSE 断线或推送失败时仍能获取最新任务状态
    startPolling() {
      if (this.pollTimer) return
      this.pollTimer = setInterval(() => {
        if (!this.task || (this.task.status !== 'done' && this.task.status !== 'failed')) {
          this.fetchDetail(false)
        } else {
          this.stopPolling()
        }
      }, 3000)
    },
    stopPolling() {
      if (this.pollTimer) {
        clearInterval(this.pollTimer)
        this.pollTimer = null
      }
    },
    // 采纳/忽略建议，并同步更新本地状态
    feedback(clause, action) {
      submitClauseFeedback(clause.id, { action, feedback: '' })
        .then(() => {
          clause.accepted = action
          this.$message.success(action === 'accepted' ? '已采纳建议' : '已忽略该建议')
        })
        .catch(() => {})
    },
    // 下载报告，扩展名按后端实际生成的 .docx 或 .doc 处理
    downloadReport() {
      if (!this.task) return
      downloadReviewReport(this.task.id)
        .then(blob => {
          const url = window.URL.createObjectURL(new Blob([blob]))
          const link = document.createElement('a')
          link.href = url
          const baseName = (this.task.file_name || '合同').replace(/\.[^.]+$/, '')
          const ext = (this.task.report_path && this.task.report_path.match(/\.[^.]+$/)) ? this.task.report_path.match(/\.[^.]+$/)[0] : '.docx'
          link.download = baseName + '_审查报告' + ext
          document.body.appendChild(link)
          link.click()
          document.body.removeChild(link)
          window.URL.revokeObjectURL(url)
        })
        .catch(() => {})
    },
    riskCount(level) {
      const counts = (this.task && this.task.summary && this.task.summary.risk_counts) || {}
      return counts[level] || 0
    },
    riskLabel(level) {
      const map = { high: '高风险', medium: '中风险', low: '低风险', none: '无风险' }
      return map[level] || level
    },
    riskTagType(level) {
      if (level === 'high') return 'danger'
      if (level === 'medium') return 'warning'
      if (level === 'low') return 'info'
      return 'success'
    },
    clauseTypeLabel(type) {
      return CLAUSE_TYPE_MAP[type] || type || '其他条款'
    },
    contractTypeLabel(type) {
      return CONTRACT_TYPE_MAP[type] || type || '通用合同'
    },
    statusLabel(status) {
      const map = {
        pending: '等待审查',
        parsing: '解析合同',
        splitting: '切分条款',
        checking: '规则检查',
        judging: '智能审查',
        reporting: '生成报告',
        done: '审查完成',
        failed: '审查失败'
      }
      return map[status] || status
    },
    statusTagType(status) {
      if (status === 'done') return 'success'
      if (status === 'failed') return 'danger'
      if (status === 'pending') return 'info'
      return 'warning'
    }
  }
}
</script>

<style scoped>
.detail-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #f0f2f5;
}

.detail-header {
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

.detail-title {
  display: flex;
  align-items: center;
  font-size: 17px;
  font-weight: 600;
}

.detail-logo {
  margin-right: 8px;
  font-size: 20px;
}

.detail-actions {
  display: flex;
  align-items: center;
}

.nav-btn {
  color: #ffd04b;
  margin-right: 16px;
  font-size: 14px;
}

.detail-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
  max-width: 1000px;
  width: 100%;
  margin: 0 auto;
}

.summary-card,
.clause-card {
  border-radius: 8px;
}

.clause-card {
  margin-top: 18px;
}

.summary-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
}

.file-name {
  font-size: 18px;
  font-weight: 600;
  color: #303133;
}

.file-meta {
  margin-top: 6px;
  font-size: 13px;
  color: #909399;
}

.divider {
  margin: 0 6px;
}

.summary-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.running-box {
  margin-top: 18px;
  padding: 14px;
  background: #f7f8fa;
  border-radius: 6px;
}

.running-text {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 13px;
  color: #606266;
}

.muted {
  color: #909399;
}

.summary-grid {
  display: flex;
  margin-top: 18px;
  border-top: 1px solid #ebeef5;
  border-bottom: 1px solid #ebeef5;
}

.summary-item {
  flex: 1;
  text-align: center;
  padding: 16px 8px;
  border-right: 1px solid #ebeef5;
}

.summary-item:last-child {
  border-right: none;
}

.summary-value {
  font-size: 24px;
  font-weight: 600;
  color: #1f3a5f;
}

.summary-value.high {
  color: #f56c6c;
}

.summary-value.medium {
  color: #e6a23c;
}

.summary-value.low {
  color: #909399;
}

.summary-value.score {
  color: #2d6a9f;
}

.summary-label {
  margin-top: 4px;
  font-size: 12px;
  color: #909399;
}

.top-risks {
  margin-top: 14px;
  font-size: 13px;
  color: #606266;
}

.top-title {
  color: #909399;
}

.top-tag {
  margin-right: 6px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.card-title {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
}

.empty-result {
  padding: 40px;
  text-align: center;
  color: #909399;
}

.clause-item {
  margin-bottom: 16px;
  padding: 16px;
  border: 1px solid #ebeef5;
  border-left-width: 4px;
  border-radius: 6px;
  background: #fff;
}

.clause-item.risk-high {
  border-left-color: #f56c6c;
}

.clause-item.risk-medium {
  border-left-color: #e6a23c;
}

.clause-item.risk-low {
  border-left-color: #909399;
}

.clause-item.risk-none {
  border-left-color: #67c23a;
}

.clause-title-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.clause-no {
  font-weight: 600;
  color: #1f3a5f;
}

.clause-title {
  color: #303133;
}

.clause-section {
  margin-top: 12px;
}

.section-label {
  font-size: 12px;
  color: #909399;
  margin-bottom: 5px;
}

.clause-content {
  margin: 0;
  padding: 10px 12px;
  background: #f7f8fa;
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.7;
  color: #606266;
}

.section-text {
  font-size: 13px;
  line-height: 1.7;
  color: #303133;
  white-space: pre-wrap;
}

.section-text.suggestion {
  color: #1f3a5f;
  background: #f0f7ff;
  padding: 8px 10px;
  border-radius: 4px;
}

.mini-tag {
  margin-right: 6px;
  margin-bottom: 4px;
}

.legal-basis {
  margin-bottom: 8px;
  padding: 8px 10px;
  background: #f7f8fa;
  border-radius: 4px;
}

.basis-source {
  font-size: 12px;
  color: #2d6a9f;
  margin-bottom: 2px;
}

.basis-snippet {
  font-size: 12px;
  color: #909399;
  line-height: 1.6;
}

.feedback-row {
  margin-top: 14px;
  padding-top: 10px;
  border-top: 1px dashed #e4e7ed;
  text-align: right;
}
</style>
