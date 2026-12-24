import axios from 'axios'
import { Message } from 'element-ui'
import router from '@/router'
import { getToken } from '@/utils/auth'

// 创建 axios 实例
const service = axios.create({
  baseURL: process.env.VUE_APP_BASE_API || '/api',
  timeout: 120000
})

// 请求拦截器：除登录相关接口（authExclude）外，统一携带 token
service.interceptors.request.use(
  config => {
    const token = getToken()
    if (token && !config.authExclude) {
      config.headers['Authorization'] = 'Bearer ' + token
    }
    return config
  },
  error => Promise.reject(error)
)

// 响应拦截器：统一处理 code
service.interceptors.response.use(
  response => {
    const res = response.data
    // 后端返回 ApiResponse 结构 { code, msg, data }
    if (res && res.code !== undefined) {
      if (res.code === 200) {
        return res
      }
      Message.error(res.msg || '请求失败')
      return Promise.reject(new Error(res.msg || '请求失败'))
    }
    // 无 code 字段的响应（如文件上传成功返回空体），直接返回
    return res
  },
  error => {
    if (error.response) {
      const status = error.response.status
      if (status === 401) {
        Message.error('登录已过期，请重新登录')
        router.push('/login')
      } else {
        const data = error.response.data
        const msg = (data && (data.msg || data.detail)) || '请求失败（' + status + '）'
        Message.error(msg)
      }
    } else {
      Message.error(error.message || '网络异常')
    }
    return Promise.reject(error)
  }
)

export default service
