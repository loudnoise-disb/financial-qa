<template>
  <div class="chat-page">
    <!-- 消息列表区 -->
    <div class="messages-container" ref="messagesContainer">
      <div class="messages-inner">
        <MessageBubble
          v-for="msg in currentSession?.messages || []"
          :key="msg.id"
          :message="msg"
        />

        <!-- 加载状态 -->
        <div class="loading-indicator" v-if="isLoading && !isStreaming">
          <div class="loading-dots">
            <span></span><span></span><span></span>
          </div>
          <span class="loading-text">智能体正在分析...</span>
        </div>
      </div>
    </div>

    <!-- 底部输入区 -->
    <div class="chat-input-area">
      <MessageInput
        placeholder="继续提问..."
        :autofocus="true"
        @send="handleSend"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, watch, nextTick, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import MessageBubble from './MessageBubble.vue'
import MessageInput from '../input/MessageInput.vue'
import { useChat } from '../../composables/useChat.js'

const props = defineProps({
  id: {
    type: String,
    required: true
  }
})

const route = useRoute()
const { currentSession, currentSessionId, sendMessage, loadSessionDetail } = useChat()

const messagesContainer = ref(null)
const isLoading = ref(false)
const isStreaming = ref(false)

function scrollToBottom() {
  nextTick(() => {
    const el = messagesContainer.value
    if (el) {
      el.scrollTop = el.scrollHeight
    }
  })
}

// 监听消息变化自动滚动
watch(
  () => currentSession.value?.messages?.length,
  () => scrollToBottom()
)

// 监听消息内容变化（流式输出）
watch(
  () => {
    const msgs = currentSession.value?.messages
    if (!msgs || msgs.length === 0) return ''
    const last = msgs[msgs.length - 1]
    return last?.content?.length || 0
  },
  () => {
    if (currentSession.value?.messages?.length > 0) {
      const last = currentSession.value.messages[currentSession.value.messages.length - 1]
      if (last?._streaming) {
        isStreaming.value = true
      } else {
        isStreaming.value = false
      }
    }
    scrollToBottom()
  }
)

onMounted(async () => {
  // 加载会话详情（如果本地没有消息）
  if (props.id) {
    const session = currentSession.value
    if (!session || !session.messages || session.messages.length === 0) {
      await loadSessionDetail(props.id)
    }
  }
  scrollToBottom()
})

async function handleSend(content, files) {
  isLoading.value = true
  scrollToBottom()

  // 小延迟显示加载动画
  await new Promise(r => setTimeout(r, 300))

  await sendMessage(content, files)

  isLoading.value = false
  isStreaming.value = false
  scrollToBottom()
}
</script>

<style scoped>
.chat-page {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.messages-container {
  flex: 1;
  overflow-y: auto;
  padding: 24px 0;
}

.messages-inner {
  max-width: var(--content-max-width);
  margin: 0 auto;
  padding: 0 16px;
}

/* 加载指示器 */
.loading-indicator {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  max-width: var(--content-max-width);
  margin: 0 auto;
}

.loading-dots {
  display: flex;
  gap: 4px;
}

.loading-dots span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-primary);
  animation: dotPulse 1.4s infinite ease-in-out both;
}

.loading-dots span:nth-child(1) { animation-delay: 0s; }
.loading-dots span:nth-child(2) { animation-delay: 0.16s; }
.loading-dots span:nth-child(3) { animation-delay: 0.32s; }

@keyframes dotPulse {
  0%, 80%, 100% {
    transform: scale(0.4);
    opacity: 0.4;
  }
  40% {
    transform: scale(1);
    opacity: 1;
  }
}

.loading-text {
  font-size: 13px;
  color: var(--color-text-secondary);
}

/* 底部输入区 */
.chat-input-area {
  padding: 12px 16px 20px;
  border-top: 1px solid var(--color-border-light);
  background: var(--color-bg-white);
}
</style>
