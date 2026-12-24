const TOKEN_KEY = 'law_assistant_token'
const USERNAME_KEY = 'law_assistant_username'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function removeToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export function getUsername() {
  return localStorage.getItem(USERNAME_KEY)
}

export function setUsername(username) {
  localStorage.setItem(USERNAME_KEY, username)
}

export function removeUsername() {
  localStorage.removeItem(USERNAME_KEY)
}

// 从 jwt token 中解析用户名（payload 为 base64 编码的 json）
export function getUsernameFromToken(token) {
  if (!token) return ''
  try {
    const base64Url = token.split('.')[1]
    const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/')
    const payload = JSON.parse(window.atob(base64))
    return payload.username || ''
  } catch (e) {
    return ''
  }
}
