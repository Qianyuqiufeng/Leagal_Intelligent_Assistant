<template>
  <div class="review-page">
    <div class="review-header">
      <div class="review-title">
        <span class="review-logo">⚖</span>
        <span>合同智能审查</span>
      </div>
      <div class="review-actions">
        <el-button type="text" icon="el-icon-chat-dot-round" class="nav-btn" @click="$router.push('/chat')">
          法律咨询
        </el-button>
        <el-button
          v-if="isAdmin"
          type="text"
          icon="el-icon-upload2"
          class="nav-btn"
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
            <el-dropdown-item command="logout" icon="el-icon-switch-button">退出登录</el-dropdown-item>
          </el-dropdown-menu>
        </el-dropdown>
      </div>
    </div>

    <div class="review-body">
      <el-card class="upload-card" shadow="never">
        <div slot="header" class="card-header">
          <span class="card-title">上传合同并开始审查</span>
          <el-tag type="info" effect="plain">规则引擎 + LLM + 可选法条检索</el-tag>
        </div>

        <div class="form-row">
          <div class="form-item">
            <div class="form-label">合同类型</div>
            <el-select v-model="form.contract_type" size="small" class="type-select">
              <el-option
                v-for="item in contractTypes"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
          </div>
          <div class="form-item">
            <div class="form-label">审查选项</div>
            <el-checkbox v-model="form.enable_legal_basis">同时检索法条依据（速度较慢）</el-checkbox>
          </div>
        </div>

        <el-upload
          ref="upload"
          class="upload-drag"
          drag
          action="#"
          :auto-upload="false"
          :limit="1"
          :on-change="handleChange"
          :on-remove="handleRemove"
          accept=".pdf,.doc,.docx,.txt,.md"
        >
          <i class="el-icon-upload"></i>
          <div class="el-upload__text">将合同文件拖到此处，或<em>点击选择文件</em></div>
          <div class="el-upload__tip" slot="tip">
            支持 pdf / doc / docx / txt / md，单个文件不超过20MB
          </div>
        </el-upload>

        <div class="submit-row">
          <el-button
            type="primary"
            :loading="uploading"
            :disabled="!selectedFile"
            icon="el-icon-search"
            @click="startReview"
          >
            {{ uploading ? '正在创建审查任务...' : '开始审查' }}
          </el-button>
        </div>
      </el-card>

      <el-card class="task-card" shadow="never">
        <div slot="header" class="card-header">
          <span class="card-title">审查记录</span>
          <el-button type="text" icon="el-icon-refresh" @click="fetchTasks">刷新</el-button>
        </div>

        <el-table v-loading="loading" :data="tasks" size="small" class="task-table">
          <el-table-column prop="file_name" label="合同文件" min-width="180" show-overflow-tooltip />
          <el-table-column label="类型" width="100">
            <template slot-scope="scope">
              {{ contractTypeLabel(scope.row.contract_type) }}
            </template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template slot-scope="scope">
              <el-tag size="mini" :type="statusTagType(scope.row.status)">
                {{ statusLabel(scope.row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="进度" width="130">
            <template slot-scope="scope">
              <el-progress
                :percentage="scope.row.progress || 0"
                :stroke-width="7"
                :status="scope.row.status === 'failed' ? 'exception' : ''"
              />
            </template>
          </el-table-column>
          <el-table-column label="风险分布" width="190">
            <template slot-scope="scope">
              <div v-if="scope.row.summary" class="risk-inline">
                <span class="risk-dot high"></span>高 {{ riskCount(scope.row, 'high') }}
                <span class="risk-dot medium"></span>中 {{ riskCount(scope.row, 'medium') }}
                <span class="risk-dot low"></span>低 {{ riskCount(scope.row, 'low') }}
              </div>
              <span v-else class="muted">-</span>
            </template>
          </el-table-column>
          <el-table-column label="评分" width="80">
            <template slot-scope="scope">
              <span v-if="scope.row.summary" class="score">{{ scope.row.summary.score }}</span>
              <span v-else class="muted">-</span>
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="创建时间" width="170" show-overflow-tooltip />
          <el-table-column label="操作" width="170" fixed="right">
            <template slot-scope="scope">
              <el-button type="text" size="mini" @click="viewDetail(scope.row)">查看详情</el-button>
              <el-button
                type="text"
                size="mini"
                :disabled="scope.row.status !== 'done' || !scope.row.report_path"
                @click="downloadReport(scope.row)"
              >
                下载报告
              </el-button>
            </template>
          </el-table-column>
        </el-table>

        <div class="pagination-row">
          <el-pagination
            background
            layout="total, prev, pager, next"
            :total="total"
            :page-size="pageSize"
            :current-page="page"
            @current-change="handlePageChange"
          />
        </div>
      </el-card>
    </div>
  </div>
</template>

<script>
import { createReviewTask, listReviewTasks, downloadReviewReport } from '@/api/review'

// 与后端 review/constants.py 中的合同类型保持一致
const CONTRACT_TYPES = [
  { value: 'general', label: '通用合同' },
  { value: 'lease', label: '租赁合同' },
  { value: 'sale', label: '买卖合同' },
  { value: 'labor', label: '劳动合同' },
  { value: 'service', label: '服务合同' },
  { value: 'loan', label: '借款合同' }
]

const CONTRACT_TYPE_MAP = CONTRACT_TYPES.reduce((result, item) => {
  result[item.value] = item.label
  return result
}, {})

export default {
  name: 'Review',
  data() {
    return {
      contractTypes: CONTRACT_TYPES,
      // 上传表单：合同类型 + 是否同时检索法条
      form: {
        contract_type: 'general',
        enable_legal_basis: false
      },
      selectedFile: null,
      uploading: false,
      loading: false,
      tasks: [],
      total: 0,
      page: 1,
      pageSize: 10,
      // 定时刷新任务列表，让运行中的进度自动更新
      pollTimer: null
    }
  },
  computed: {
    username() {
      return this.$store.getters.username
    },
    isAdmin() {
      return this.$store.getters.isAdmin
    }
  },
  mounted() {
    this.fetchTasks()
    // 审查是异步任务，列表页每5秒刷新一次状态和进度
    this.pollTimer = setInterval(this.fetchTasks, 5000)
  },
  beforeDestroy() {
    if (this.pollTimer) clearInterval(this.pollTimer)
  },
  methods: {
    // 选择文件时先做格式和大小校验，减少无效请求
    handleChange(file) {
      const suffix = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
      if (!['.pdf', '.doc', '.docx', '.txt', '.md'].includes(suffix)) {
        this.$message.error('仅支持 pdf、doc、docx、txt、md 格式')
        this.$refs.upload.clearFiles()
        this.selectedFile = null
        return
      }
      if (file.size / 1024 / 1024 > 20) {
        this.$message.error('合同文件不能超过20MB')
        this.$refs.upload.clearFiles()
        this.selectedFile = null
        return
      }
      this.selectedFile = file.raw
    },
    handleRemove() {
      this.selectedFile = null
    },
    // 创建审查任务，成功后直接进入详情页查看进度
    startReview() {
      if (!this.selectedFile || this.uploading) return
      this.uploading = true
      createReviewTask(
        this.selectedFile,
        this.form.contract_type,
        this.form.enable_legal_basis
      )
        .then(res => {
          const taskId = res.data && res.data.task_id
          this.$message.success('审查任务已创建')
          this.$refs.upload.clearFiles()
          this.selectedFile = null
          if (taskId) {
            this.$router.push('/review/' + taskId)
          } else {
            this.fetchTasks()
          }
        })
        .finally(() => {
          this.uploading = false
        })
    },
    // 拉取任务列表；loading 用于防止定时刷新和手动刷新并发
    fetchTasks() {
      if (this.loading) return
      this.loading = true
      listReviewTasks({ page: this.page, page_size: this.pageSize })
        .then(res => {
          const data = res.data || {}
          this.tasks = data.items || []
          this.total = data.total || 0
        })
        .catch(() => {})
        .finally(() => {
          this.loading = false
        })
    },
    handlePageChange(page) {
      this.page = page
      this.fetchTasks()
    },
    viewDetail(row) {
      this.$router.push('/review/' + row.id)
    },
    // 以 Blob 形式下载报告，扩展名跟随后端实际生成的文件类型
    downloadReport(row) {
      downloadReviewReport(row.id)
        .then(blob => {
          const url = window.URL.createObjectURL(new Blob([blob]))
          const link = document.createElement('a')
          link.href = url
          const baseName = (row.file_name || '合同').replace(/\.[^.]+$/, '')
          const ext = (row.report_path && row.report_path.match(/\.[^.]+$/)) ? row.report_path.match(/\.[^.]+$/)[0] : '.docx'
          link.download = baseName + '_审查报告' + ext
          document.body.appendChild(link)
          link.click()
          document.body.removeChild(link)
          window.URL.revokeObjectURL(url)
        })
        .catch(() => {})
    },
    contractTypeLabel(value) {
      return CONTRACT_TYPE_MAP[value] || value || '通用合同'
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
    },
    riskCount(row, level) {
      const counts = (row.summary && row.summary.risk_counts) || {}
      return counts[level] || 0
    },
    handleCommand(command) {
      if (command === 'logout') {
        this.$store.commit('CLEAR')
        this.$router.replace('/login')
      }
    }
  }
}
</script>

<style scoped>
.review-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #f0f2f5;
}

.review-header {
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

.review-title {
  display: flex;
  align-items: center;
  font-size: 17px;
  font-weight: 600;
}

.review-logo {
  margin-right: 8px;
  font-size: 20px;
}

.review-actions {
  display: flex;
  align-items: center;
}

.nav-btn {
  color: #ffd04b;
  margin-right: 16px;
  font-size: 14px;
}

.user-dropdown {
  cursor: pointer;
  color: #fff;
  outline: none;
}

.review-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
  max-width: 1180px;
  width: 100%;
  margin: 0 auto;
}

.upload-card,
.task-card {
  border-radius: 8px;
}

.task-card {
  margin-top: 18px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-title {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
}

.form-row {
  display: flex;
  align-items: center;
  gap: 28px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.form-item {
  display: flex;
  align-items: center;
}

.form-label {
  font-size: 13px;
  color: #909399;
  margin-right: 10px;
}

.type-select {
  width: 160px;
}

.upload-drag {
  width: 100%;
}

.submit-row {
  margin-top: 18px;
  text-align: center;
}

.risk-inline {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #606266;
}

.risk-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
  margin-right: 2px;
}

.risk-dot.high {
  background: #f56c6c;
}

.risk-dot.medium {
  background: #e6a23c;
}

.risk-dot.low {
  background: #909399;
}

.score {
  font-weight: 600;
  color: #1f3a5f;
}

.muted {
  color: #c0c4cc;
}

.pagination-row {
  margin-top: 16px;
  text-align: right;
}
</style>
