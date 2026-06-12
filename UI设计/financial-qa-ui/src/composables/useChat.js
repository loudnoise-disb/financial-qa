import { ref, computed, nextTick } from 'vue'
import { useRouter } from 'vue-router'

// ── 全局状态 ──────────────────────────────────────────
const sessions = ref([])
const currentSessionId = ref(null)
const deepThinkingEnabled = ref(false)
const sidebarCollapsed = ref(false)
const isSending = ref(false)  // 正在发送消息/等待 AI 回复

export function useChat() {
  const router = useRouter()

  const currentSession = computed(() => {
    return sessions.value.find(s => s.id === currentSessionId.value) || null
  })

  const sortedSessions = computed(() => {
    return [...sessions.value].sort((a, b) =>
      new Date(b.createdAt) - new Date(a.createdAt)
    )
  })

  // ── 加载会话列表 ──────────────────────────────────
  async function loadSessions() {
    try {
      const resp = await fetch('/api/sessions')
      const data = await resp.json()
      sessions.value = data.sessions || []
    } catch (e) {
      console.error('加载会话列表失败:', e)
    }
  }

  // ── 加载会话详情（含消息） ────────────────────────
  async function loadSessionDetail(sessionId) {
    try {
      const resp = await fetch(`/api/sessions/${sessionId}`)
      if (!resp.ok) return null
      const data = await resp.json()
      // 更新或插入到 sessions 数组
      const idx = sessions.value.findIndex(s => s.id === sessionId)
      const sessionObj = { ...data, messages: data.messages || [] }
      if (idx !== -1) {
        sessions.value[idx] = sessionObj
      } else {
        sessions.value.unshift(sessionObj)
      }
      return sessionObj
    } catch (e) {
      console.error('加载会话详情失败:', e)
      return null
    }
  }

  // ── 切换会话 ──────────────────────────────────────
  async function switchSession(id) {
    currentSessionId.value = id
    router.push({ name: 'chat', params: { id } })

    // 如果本地没有该会话的消息，从 API 加载
    const session = sessions.value.find(s => s.id === id)
    if (!session || !session.messages) {
      await loadSessionDetail(id)
    }
  }

  // ── 删除会话 ──────────────────────────────────────
  async function deleteSession(id) {
    try {
      await fetch(`/api/sessions/${id}`, { method: 'DELETE' })
    } catch (e) {
      console.error('删除会话失败:', e)
    }

    const index = sessions.value.findIndex(s => s.id === id)
    if (index !== -1) {
      sessions.value.splice(index, 1)
    }
    if (currentSessionId.value === id) {
      currentSessionId.value = null
      router.push({ name: 'home' })
    }
  }

  function goHome() {
    currentSessionId.value = null
    router.push({ name: 'home' })
  }

  // ── 上传文件 ──────────────────────────────────────
  async function uploadFiles(files) {
    const fileIds = []
    for (const file of files) {
      if (!(file instanceof File)) continue
      try {
        const formData = new FormData()
        formData.append('file', file)
        const resp = await fetch('/api/files/upload', {
          method: 'POST',
          body: formData,
        })
        const data = await resp.json()
        if (data.fileId) {
          fileIds.push(data.fileId)
        }
      } catch (e) {
        console.error('文件上传失败:', e)
      }
    }
    return fileIds
  }

  // ── 发送消息（核心 — SSE 流式） ──────────────────
  async function sendMessage(content, files = []) {
    if (isSending.value) return
    isSending.value = true

    // 1. 上传文件获取 fileIds
    let fileIds = []
    if (files.length > 0) {
      fileIds = await uploadFiles(files)
    }

    // 2. 构建请求体
    const body = {
      content,
      deepThinking: deepThinkingEnabled.value,
      fileIds,
    }

    // 3. 判断是新会话还是已有会话
    const isNewSession = !currentSessionId.value
    const url = isNewSession
      ? '/api/sessions'
      : `/api/sessions/${currentSessionId.value}/messages`

    // 4. 如果是新会话，先在本地创建占位会话
    let session
    if (isNewSession) {
      const tempId = `temp-${Date.now()}`
      const title = content.slice(0, 20) + (content.length > 20 ? '...' : '')
      session = {
        id: tempId,
        title,
        createdAt: new Date().toISOString(),
        deepThinking: deepThinkingEnabled.value,
        messages: [],
      }
      sessions.value.unshift(session)
      currentSessionId.value = tempId
    } else {
      session = currentSession.value
    }

    if (!session) {
      isSending.value = false
      return
    }

    // 5. 添加用户消息到本地
    const userMsg = {
      id: `user-${Date.now()}`,
      role: 'user',
      content,
      deepThinking: deepThinkingEnabled.value,
      files: files.map(f => ({ name: f.name, size: f.size })),
      timestamp: new Date().toISOString(),
    }
    session.messages.push(userMsg)

    // 6. 添加 AI 占位消息
    const aiMsg = {
      id: `ai-${Date.now()}`,
      role: 'assistant',
      content: '',
      thinkingProcess: null,
      sources: [],
      timestamp: new Date().toISOString(),
      _streaming: true,
    }
    session.messages.push(aiMsg)

    // 7. 发起 SSE 请求
    try {
      const resp = await fetch(url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'text/event-stream',
        },
        body: JSON.stringify(body),
      })

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let thinkingText = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })

        // 按双换行分割 SSE 事件
        const parts = buffer.split('\n\n')
        buffer = parts.pop() // 保留不完整的部分

        for (const part of parts) {
          const event = parseSSEEvent(part)
          if (!event) continue

          switch (event.type) {
            case 'session_created':
              // 替换临时 session ID
              const realId = event.data.id
              const oldId = currentSessionId.value
              currentSessionId.value = realId
              session.id = realId
              session.title = event.data.title
              session.createdAt = event.data.createdAt
              // 更新 URL
              router.replace({ name: 'chat', params: { id: realId } })
              break

            case 'start':
              aiMsg.id = event.data.messageId
              break

            case 'thinking':
              thinkingText += event.data.chunk || ''
              aiMsg.thinkingProcess = thinkingText
              break

            case 'thinking_done':
              // 思考过程结束
              break

            case 'content':
              aiMsg.content += event.data.chunk || ''
              await nextTick()
              break

            case 'sources':
              aiMsg.sources = event.data.sources || []
              break

            case 'done':
              aiMsg._streaming = false
              aiMsg.timestamp = event.data.timestamp || new Date().toISOString()
              break

            case 'error':
              aiMsg.content += `\n\n> **错误**：${event.data.message || '智能体处理失败'}`
              aiMsg._streaming = false
              break
          }
        }
      }

      // 确保流结束
      aiMsg._streaming = false

    } catch (e) {
      console.error('SSE 请求失败:', e)
      aiMsg.content = '网络请求失败，请检查后端服务是否启动。'
      aiMsg._streaming = false
    }

    isSending.value = false

    // 8. 刷新侧边栏列表
    await loadSessions()
  }

  function toggleDeepThinking() {
    deepThinkingEnabled.value = !deepThinkingEnabled.value
  }

  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  // ── SSE 事件解析 ──────────────────────────────────
  function parseSSEEvent(text) {
    let eventType = null
    let dataStr = null

    for (const line of text.split('\n')) {
      if (line.startsWith('event: ')) {
        eventType = line.slice(7).trim()
      } else if (line.startsWith('data: ')) {
        dataStr = line.slice(6)
      }
    }

    if (!eventType || !dataStr) return null

    try {
      return { type: eventType, data: JSON.parse(dataStr) }
    } catch {
      return { type: eventType, data: {} }
    }
  }

  return {
    sessions,
    currentSession,
    currentSessionId,
    sortedSessions,
    deepThinkingEnabled,
    sidebarCollapsed,
    isSending,
    sendMessage,
    switchSession,
    deleteSession,
    goHome,
    toggleDeepThinking,
    toggleSidebar,
    loadSessions,
    loadSessionDetail,
  }
}
