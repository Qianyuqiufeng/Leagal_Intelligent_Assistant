import request from './request'

// 用户名密码登录
export function login(data) {
  return request({
    url: '/auth/login',
    method: 'post',
    data,
    authExclude: true
  })
}

// 发送邮箱验证码
export function sendVcode(email) {
  return request({
    url: '/auth/vcode',
    method: 'get',
    params: { email },
    authExclude: true
  })
}

// 邮箱验证码登录
export function loginByEmail(data) {
  return request({
    url: '/auth/login/email',
    method: 'post',
    data,
    authExclude: true
  })
}
