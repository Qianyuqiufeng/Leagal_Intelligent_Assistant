/**
 * 合同智能审查接口封装。
 * 普通接口复用 axios 实例；SSE 进度流使用 fetch + ReadableStream。
 */
import request from './request'
import { getToken } from '@/utils/auth'
import { createSSEParser } from '@/utils/sse'

const BASE_URL = process.env.VUE_APP_SSE_URL || process.env.VUE_APP_BASE_API || '/api'

/**
 * 上传合同并创建审查任务。
 * @param {File} file 合同文件
 * @param {string} contractType 合同类型编码
 * @param {boolean} enableLegalBasis 是否同时检索法条依据
 */
export function createReviewTask(file, contractType, enableLegalBasis) {
  const data = new FormData()
  data.append('file', file)
  data.append('contract_type', contractType)
  data.append('enable_legal_basis', enableLegalBasis ? 'true' : 'false')
  return request({
    url: '/review/tasks',
    method: 'post',
    data,
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000
  })
}

/**
 * 分页查询审查任务列表。
 * @param {{page:number,page_size:number}} params
 */
export function listReviewTasks(params) {
  return request({
    url: '/review/tasks',
    method: 'get',
    params
  })
}

/**
 * 查询审查任务详情（含条款级结果）。
 * @param {string} taskId
 */
export function getReviewTask(taskId) {
  return request({
    url: `/review/tasks/${taskId}`,
    method: 'get'
  })
}

/**
 * 提交条款建议的采纳/忽略反馈。
 * @param {number} clauseId
 * @param {{action:string,feedback?:string}} payload
 */
export function submitClauseFeedback(clauseId, payload) {
  return request({
    url: `/review/clauses/${clauseId}/feedback`,
    method: 'post',
    data: payload
  })
}

/**
 * 下载审查报告，返回 Blob。
 * @param {string} taskId
 */
export function downloadReviewReport(taskId) {
  return request({
    url: `/review/tasks/${taskId}/report`,
    method: 'get',
    responseType: 'blob',
    timeout: 120000
  })
}

/**
 * 订阅审查进度 SSE。
 * @param {string} taskId
 * @param {function} parser createSSEParser 生成的解析函数
 * @param {{onStatus?:function,onUnauthorized?:function,onError?:function}} callbacks
 * @returns {{cancel:function}} 取消句柄
 */
export function streamReviewTask(taskId, parser, callbacks = {}) {
  const controller = new AbortController()
  const token = getToken()
  const { onStatus, onUnauthorized, onError } = callbacks

  const setStatus = status => {
    if (typeof onStatus === 'function') onStatus(status)
  }

  const run = async () => {
    try {
      setStatus('connecting')
      const response = await fetch(`${BASE_URL}/review/tasks/${taskId}/stream`, {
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

      while (true) {
        const { done, value } = await reader.read()
        if (done) {
          accumulated += decoder.decode()
          parser(accumulated)
          break
        }
        accumulated += decoder.decode(value, { stream: true })
        parser(accumulated)
      }
      setStatus('closed')
    } catch (error) {
      if (error && error.name === 'AbortError') {
        setStatus('stopped')
        return
      }
      setStatus('error')
      if (typeof onError === 'function') {
        onError(error instanceof Error ? error : new Error('网络异常'))
      }
    }
  }

  run()

  return { cancel: () => controller.abort() }
}

export { createSSEParser }
