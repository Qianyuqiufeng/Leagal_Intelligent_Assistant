<template>
  <div class="admin-page">
    <!-- 顶部导航栏 -->
    <div class="admin-header">
      <div class="admin-title">
        <span class="admin-logo">⚖</span>
        <span>文档上传管理</span>
      </div>
      <div class="admin-actions">
        <el-button type="text" icon="el-icon-chat-dot-round" class="nav-btn" @click="$router.push('/chat')">
          返回对话
        </el-button>
        <!-- 从文档管理页进入合同智能审查 -->
        <el-button type="text" icon="el-icon-document-checked" class="nav-btn" @click="$router.push('/review')">
          合同审查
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

    <div class="admin-body">
      <el-card class="upload-card" shadow="never">
        <div slot="header" class="card-header">
          <span class="card-title">上传法律文档并构建索引</span>
          <el-tag type="info" effect="plain">POST /api/admin/upload</el-tag>
        </div>

        <!-- 索引重建选项 -->
        <div class="flag-section">
          <div class="flag-title">索引重建选项</div>
          <el-checkbox v-model="flags.vector">重建向量索引（vector_delete_flag）</el-checkbox>
          <el-checkbox v-model="flags.bm25">重建 BM25 索引（bm25_delete_flag）</el-checkbox>
          <el-checkbox v-model="flags.neo4j">重建知识图谱索引（neo4j_delete_flag）</el-checkbox>
        </div>

        <!-- 文件上传 -->
        <el-upload
          ref="upload"
          class="upload-drag"
          drag
          action="#"
          :auto-upload="false"
          :limit="1"
          :on-change="handleChange"
          :on-remove="handleRemove"
          :before-upload="beforeUpload"
          :http-request="handleUpload"
          accept=".pdf,.doc,.docx,.txt,.md"
        >
          <i class="el-icon-upload"></i>
          <div class="el-upload__text">将文件拖到此处，或<em>点击选择文件</em></div>
          <div class="el-upload__tip" slot="tip">
            支持 pdf / word / txt 等法律文档，上传成功后自动完成向量、BM25、知识图谱索引构建
          </div>
        </el-upload>

        <div class="submit-row">
          <el-button
            type="primary"
            :loading="uploading"
            :disabled="!selectedFile"
            icon="el-icon-upload2"
            @click="startUpload"
          >
            {{ uploading ? '正在上传并构建索引...' : '开始上传' }}
          </el-button>
        </div>
      </el-card>

      <!-- 接口说明 -->
      <el-card class="api-card" shadow="never">
        <div slot="header" class="card-header">
          <span class="card-title">接口说明</span>
        </div>
        <ul class="api-list">
          <li><b>地址：</b>POST /api/admin/upload</li>
          <li><b>参数：</b>file（文件），可选查询参数 vector_delete_flag、bm25_delete_flag、neo4j_delete_flag（布尔值）</li>
          <li><b>说明：</b>上传文档后自动完成切分、向量化与索引构建，供对话检索使用</li>
        </ul>
      </el-card>
    </div>
  </div>
</template>

<script>
import { uploadFile } from '@/api/upload'

export default {
  name: 'Admin',
  data() {
    return {
      flags: {
        vector: false,
        bm25: false,
        neo4j: false
      },
      selectedFile: null,
      uploading: false
    }
  },
  computed: {
    username() {
      return this.$store.getters.username
    }
  },
  methods: {
    handleChange(file) {
      this.selectedFile = file
    },

    handleRemove() {
      this.selectedFile = null
    },

    beforeUpload(file) {
      const isLt50M = file.size / 1024 / 1024 < 50
      if (!isLt50M) {
        this.$message.error('文件大小不能超过 50MB')
      }
      return isLt50M
    },

    // 自定义上传请求：对接 POST /api/admin/upload
    handleUpload(option) {
      const formData = new FormData()
      formData.append('file', option.file)

      uploadFile(formData, {
        vector_delete_flag: this.flags.vector,
        bm25_delete_flag: this.flags.bm25,
        neo4j_delete_flag: this.flags.neo4j
      })
        .then(() => {
          option.onSuccess()
          this.$message.success('上传成功，索引构建完成')
          this.$refs.upload.clearFiles()
          this.selectedFile = null
        })
        .catch(err => {
          option.onError(err)
        })
        .finally(() => {
          this.uploading = false
        })
    },

    startUpload() {
      if (!this.selectedFile) {
        this.$message.warning('请先选择文件')
        return
      }
      this.uploading = true
      this.$refs.upload.submit()
    },

    handleCommand(cmd) {
      if (cmd === 'logout') {
        this.$store.commit('CLEAR')
        this.$router.replace('/login')
      }
    }
  }
}
</script>

<style scoped>
.admin-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #f0f2f5;
}

.admin-header {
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

.admin-title {
  display: flex;
  align-items: center;
  font-size: 17px;
  font-weight: 600;
}

.admin-logo {
  margin-right: 8px;
  font-size: 20px;
}

.admin-actions {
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

.admin-body {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
  max-width: 860px;
  width: 100%;
  margin: 0 auto;
}

.upload-card,
.api-card {
  border-radius: 8px;
}

.api-card {
  margin-top: 20px;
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

.flag-section {
  margin-bottom: 20px;
}

.flag-title {
  font-size: 13px;
  color: #909399;
  margin-bottom: 10px;
}

.flag-section .el-checkbox {
  margin-right: 24px;
}

.upload-drag {
  width: 100%;
}

.submit-row {
  margin-top: 20px;
  text-align: center;
}

.api-list {
  margin: 0;
  padding-left: 20px;
  line-height: 2;
  color: #606266;
}
</style>
