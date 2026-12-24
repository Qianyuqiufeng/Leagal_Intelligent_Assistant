<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-header">
        <div class="login-logo">⚖</div>
        <div class="login-title">法律智能助手</div>
        <div class="login-subtitle">Law Assistant · RAG 智能法律咨询</div>
      </div>

      <el-tabs v-model="activeTab" stretch>
        <!-- 用户名密码登录（用户名为 admin 时为管理员登录） -->
        <el-tab-pane label="用户名登录" name="password">
          <el-form
            ref="loginForm"
            :model="loginForm"
            :rules="loginRules"
            label-position="top"
          >
            <el-form-item label="用户名" prop="username">
              <el-input
                v-model="loginForm.username"
                placeholder="请输入用户名（admin 为管理员）"
                prefix-icon="el-icon-user"
                clearable
              />
            </el-form-item>
            <el-form-item label="密码" prop="password">
              <el-input
                v-model="loginForm.password"
                type="password"
                placeholder="请输入密码"
                prefix-icon="el-icon-lock"
                show-password
                clearable
                @keyup.enter.native="handleLogin"
              />
            </el-form-item>
            <el-button
              type="primary"
              class="login-btn"
              :loading="loading"
              @click="handleLogin"
            >
              登 录
            </el-button>
          </el-form>
        </el-tab-pane>

        <!-- 邮箱验证码登录 -->
        <el-tab-pane label="邮箱登录" name="email">
          <el-form
            ref="emailForm"
            :model="emailForm"
            :rules="emailRules"
            label-position="top"
          >
            <el-form-item label="邮箱" prop="email">
              <el-input
                v-model="emailForm.email"
                placeholder="请输入邮箱地址"
                prefix-icon="el-icon-message"
                clearable
              />
            </el-form-item>
            <el-form-item label="验证码" prop="vcode">
              <div class="vcode-row">
                <el-input
                  v-model="emailForm.vcode"
                  placeholder="请输入验证码"
                  prefix-icon="el-icon-key"
                  clearable
                />
                <el-button
                  class="vcode-btn"
                  :disabled="countdown > 0"
                  @click="handleSendVcode"
                >
                  {{ countdown > 0 ? countdown + 's 后重发' : '获取验证码' }}
                </el-button>
              </div>
            </el-form-item>
            <el-button
              type="primary"
              class="login-btn"
              :loading="loading"
              @click="handleEmailLogin"
            >
              登 录
            </el-button>
          </el-form>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script>
import { login, sendVcode, loginByEmail } from '@/api/auth'
import { getUsernameFromToken } from '@/utils/auth'

export default {
  name: 'Login',
  data() {
    return {
      activeTab: 'password',
      loading: false,
      countdown: 0,
      countdownTimer: null,
      loginForm: {
        username: '',
        password: ''
      },
      emailForm: {
        email: '',
        vcode: ''
      },
      loginRules: {
        username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
        password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
      },
      emailRules: {
        email: [
          { required: true, message: '请输入邮箱', trigger: 'blur' },
          { type: 'email', message: '邮箱格式不正确', trigger: 'blur' }
        ],
        vcode: [{ required: true, message: '请输入验证码', trigger: 'blur' }]
      }
    }
  },
  methods: {
    // 用户名密码登录
    handleLogin() {
      this.$refs.loginForm.validate(valid => {
        if (!valid) return
        this.loading = true
        login({
          username: this.loginForm.username,
          password: this.loginForm.password
        })
          .then(res => {
            this.handleSuccess(res.data, this.loginForm.username)
          })
          .catch(() => {})
          .finally(() => {
            this.loading = false
          })
      })
    },

    // 发送邮箱验证码
    handleSendVcode() {
      this.$refs.emailForm.validateField('email', errorMsg => {
        if (errorMsg) return
        sendVcode(this.emailForm.email)
          .then(() => {
            this.$message.success('验证码已发送，请查收邮箱')
            this.startCountdown()
          })
          .catch(() => {})
      })
    },

    // 邮箱验证码登录
    handleEmailLogin() {
      this.$refs.emailForm.validate(valid => {
        if (!valid) return
        this.loading = true
        loginByEmail({
          email: this.emailForm.email,
          vcode: this.emailForm.vcode
        })
          .then(res => {
            const username = getUsernameFromToken(res.data)
            this.handleSuccess(res.data, username)
          })
          .catch(() => {})
          .finally(() => {
            this.loading = false
          })
      })
    },

    // 登录成功后保存 token 并跳转
    handleSuccess(token, username) {
      this.$store.commit('SET_TOKEN', token)
      this.$store.commit('SET_USERNAME', username)
      this.$message.success('登录成功')
      const redirect = this.$route.query.redirect
      if (redirect && redirect !== '/login') {
        this.$router.replace(redirect)
      } else if (username === 'admin') {
        this.$router.replace('/admin')
      } else {
        this.$router.replace('/chat')
      }
    },

    startCountdown() {
      this.countdown = 60
      if (this.countdownTimer) clearInterval(this.countdownTimer)
      this.countdownTimer = setInterval(() => {
        this.countdown--
        if (this.countdown <= 0) {
          clearInterval(this.countdownTimer)
          this.countdownTimer = null
        }
      }, 1000)
    }
  },
  beforeDestroy() {
    if (this.countdownTimer) {
      clearInterval(this.countdownTimer)
      this.countdownTimer = null
    }
  }
}
</script>

<style scoped>
.login-page {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  background: linear-gradient(135deg, #1f3a5f 0%, #2d6a9f 50%, #4a90c2 100%);
}

.login-card {
  width: 400px;
  padding: 36px 36px 20px;
  background: #fff;
  border-radius: 10px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.25);
}

.login-header {
  text-align: center;
  margin-bottom: 20px;
}

.login-logo {
  font-size: 40px;
  line-height: 1;
}

.login-title {
  font-size: 22px;
  font-weight: 600;
  color: #1f3a5f;
  margin-top: 8px;
}

.login-subtitle {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}

.login-btn {
  width: 100%;
  margin-top: 8px;
}

.vcode-row {
  display: flex;
  align-items: center;
}

.vcode-row .el-input {
  flex: 1;
}

.vcode-btn {
  margin-left: 10px;
  width: 116px;
}
</style>
