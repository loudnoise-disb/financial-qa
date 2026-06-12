<template>
  <div class="new-chat-page">
    <div class="welcome-container">
      <!-- Logo -->
      <div class="welcome-logo">
        <div class="logo-icon-large">
          <svg viewBox="0 0 24 24" width="32" height="32" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M12 2L2 7l10 5 10-5-10-5z" />
            <path d="M2 17l10 5 10-5" />
            <path d="M2 12l10 5 10-5" />
          </svg>
        </div>
      </div>

      <!-- 标题 -->
      <h1 class="welcome-title">金融智能体系统协作问答</h1>
      <p class="welcome-subtitle">上传金融文档，智能检索分析，精准回答您的问题</p>

      <!-- 快捷问题 -->
      <div class="quick-prompts">
        <button
          v-for="(prompt, idx) in quickPrompts"
          :key="idx"
          class="prompt-card"
          @click="handlePromptClick(prompt)"
        >
          <div class="prompt-icon">{{ prompt.icon }}</div>
          <div class="prompt-text">{{ prompt.text }}</div>
        </button>
      </div>

      <!-- 输入框 -->
      <div class="welcome-input">
        <MessageInput
          placeholder="输入您的金融问题，或上传文档进行分析..."
          :show-hint="true"
          :autofocus="true"
          @send="handleSend"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import MessageInput from '../input/MessageInput.vue'
import { useChat } from '../../composables/useChat.js'

const emit = defineEmits(['send'])
const { sendMessage } = useChat()

const quickPrompts = [
  { icon: '📊', text: '分析最新季度财报的核心财务指标' },
  { icon: '📑', text: '审查合同中的风险条款' },
  { icon: '📈', text: '总结行业研报的投资要点' },
  { icon: '🔍', text: '对比两家公司的财务数据' }
]

function handlePromptClick(prompt) {
  handleSend(prompt.text, [])
}

async function handleSend(content, files) {
  emit('send', content, files)
  await sendMessage(content, files)
}
</script>

<style scoped>
.new-chat-page {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  overflow-y: auto;
}

.welcome-container {
  width: 100%;
  max-width: 640px;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.welcome-logo {
  margin-bottom: 24px;
}

.logo-icon-large {
  width: 60px;
  height: 60px;
  background: linear-gradient(135deg, #4D6BFE 0%, #6366F1 100%);
  border-radius: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
  box-shadow: 0 4px 20px rgba(77, 107, 254, 0.3);
}

.welcome-title {
  font-size: 22px;
  font-weight: 700;
  color: var(--color-text-primary);
  margin-bottom: 8px;
  text-align: center;
}

.welcome-subtitle {
  font-size: 14px;
  color: var(--color-text-secondary);
  margin-bottom: 32px;
  text-align: center;
}

.quick-prompts {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  width: 100%;
  margin-bottom: 32px;
}

.prompt-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg-white);
  transition: all var(--transition-fast);
  text-align: left;
}

.prompt-card:hover {
  border-color: var(--color-primary);
  background: var(--color-primary-light);
  box-shadow: var(--shadow-sm);
}

.prompt-icon {
  font-size: 18px;
  flex-shrink: 0;
}

.prompt-text {
  font-size: 13px;
  color: var(--color-text-primary);
  line-height: 1.4;
}

.welcome-input {
  width: 100%;
}
</style>
