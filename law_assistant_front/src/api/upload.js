import request from './request'

/**
 * 文档上传：POST /api/admin/upload
 * @param {FormData} data 表单数据，需包含 file 字段
 * @param {object} params 查询参数：vector_delete_flag / bm25_delete_flag / neo4j_delete_flag
 */
export function uploadFile(data, params) {
  return request({
    url: '/admin/upload',
    method: 'post',
    data,
    params,
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 180000
  })
}
