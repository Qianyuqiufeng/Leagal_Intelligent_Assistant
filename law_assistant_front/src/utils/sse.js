/**
 * SSE 增量解析器（按行状态机）
 *
 * 后台 /api/chat/ask 返回 text/event-stream，事件格式为：
 *   event: <type>
 *   data: <payload 第一行>
 *   data: <payload 续行>       // 多行内容按 data: 前缀逐行编码
 *
 *   event: <下一个type>
 *   ...
 *
 * 说明：
 * - 按单行 \n 切分（兼容 \r\n），空行表示一个事件帧结束；
 * - data 内容可能包含空行（markdown 段落），由多行 data: 表达，
 *   因此不能简单地用 \n\n 分帧；
 * - 事件帧状态（event/dataLines）保存在闭包中，跨多个数据块持续累积，
 *   保证流式逐块到达时不会丢失帧状态。
 *
 * 使用方式：
 *   const parser = createSSEParser({
 *     answer: text => ...,
 *     done: data => ...,
 *     strategy: data => ...,
 *     todos: data => ...,
 *     tool_start: data => ...,
 *     tool_end: data => ...,
 *     error: data => ...
 *   })
 *   parser(accumulatedResponseText)  // 每次收到新数据块时传入完整累积文本
 */
export function createSSEParser(handlers) {
  handlers = handlers || {}
  let processed = 0
  let event = null
  let dataLines = []

  const parseData = raw => {
    if (raw === undefined || raw === null) return raw
    try {
      return JSON.parse(raw)
    } catch (e) {
      return raw
    }
  }

  const dispatch = (eventName, data) => {
    const handler = handlers[eventName] || handlers['message']
    if (typeof handler === 'function') {
      handler(parseData(data))
    }
  }

  // 结束当前事件帧并派发
  const flush = () => {
    if (event !== null || dataLines.length) {
      dispatch(event, dataLines.join('\n'))
      event = null
      dataLines = []
    }
  }

  return function parse(text) {
    if (!text) return
    let cursor = processed

    while (cursor < text.length) {
      const idx = text.indexOf('\n', cursor)
      if (idx === -1) {
        // 最后一行不完整，等待下一块数据到达后再解析
        break
      }
      let line = text.slice(cursor, idx)
      cursor = idx + 1
      if (line.endsWith('\r')) line = line.slice(0, -1)

      if (line === '') {
        // 空行：事件帧结束
        flush()
        continue
      }

      if (line.startsWith('event:')) {
        // 新事件开始；若上一帧因数据内含空行而尚未结束，则强制结束
        flush()
        event = line.slice(6).trim()
        dataLines = []
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).replace(/^\s/, ''))
      } else {
        // 内容续行（data 中含换行的情况）
        dataLines.push(line)
      }
    }
    processed = cursor
  }
}
