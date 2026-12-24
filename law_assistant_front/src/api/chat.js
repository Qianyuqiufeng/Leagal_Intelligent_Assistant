import { getToken } from '@/utils/auth'
import { createSSEParser } from '@/utils/sse'

const BASE_URL = process.env.VUE_APP_SSE_URL || process.env.VUE_APP_BASE_API || '/api'

/**
 * SSE 流式问答：GET /api/chat/ask?query=xxx&session_id=xxx（携带 Bearer token）
 *
 * 使用 fetch + ReadableStream 逐块读取，避免 XHR/axios 的 onDownloadProgress
 * 在 text/event-stream 流式响应下不触发、或响应被缓冲导致收不到逐字结果的问题。
 *
 * @param {string} query 用户问题
 * @param {function} parser createSSEParser 生成的解析函数，每次有增量数据时调用
 * @param {object} callbacks
 *   onStatus('connecting'|'connected'|'receiving'|'closed'|'error'|'stopped'|'unauthorized')
 *   onUnauthorized()  401 未授权
 *   onError(err)      其它错误
 * @param {string} sessionId 会话ID；后端按 user_id + sessionId 读取 Redis 中的多轮历史，
 *                           为空时后端退化为单轮问答
 * @returns {{ cancel: function }} 返回取消句柄，用于停止生成
 */
export function chatAsk(query, parser, callbacks = {}, sessionId = '') {
  const controller = new AbortController()
  const token = getToken()
  const { onStatus, onUnauthorized, onError } = callbacks

  const setStatus = s => {
    if (typeof onStatus === 'function') onStatus(s)
  }

  const request = async () => {
    try {
      setStatus('connecting')

      let url = `${BASE_URL}/chat/ask?query=${encodeURIComponent(query)}`
      if (sessionId) {
        url += `&session_id=${encodeURIComponent(sessionId)}`
      }

      const response = await fetch(url, {
        method: 'GET',
        headers: token ? { Authorization: 'Bearer ' + token } : {},
        signal: controller.signal
      })

      if (!response.ok) {
        if (response.status === 401) {
          setStatus('unauthorized')
          if (typeof onUnauthorized === 'function') onUnauthorized()
        } else {
          setStatus('error')
          if (typeof onError === 'function') {
            onError(new Error('请求失败：HTTP ' + response.status))
          }
        }
        return
      }

      setStatus('connected')
      const reader = response.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let accumulated = ''
      let receivedAny = false

      // eslint-disable-next-line no-constant-condition
      while (true) {
        const { done, value } = await reader.read()
        if (done) {
          accumulated += decoder.decode()
          parser(accumulated)
          break
        }
        if (!receivedAny) {
          receivedAny = true
          setStatus('receiving')
        }
        accumulated += decoder.decode(value, { stream: true })
        parser(accumulated)
      }
      setStatus('closed')
    } catch (err) {
      if (err && err.name === 'AbortError') {
        setStatus('stopped')
        return
      }
      setStatus('error')
      if (typeof onError === 'function') {
        onError(err instanceof Error ? err : new Error('网络异常'))
      }
    }
  }

  request()

  return {
    cancel: () => controller.abort()
  }
}

export { createSSEParser }
