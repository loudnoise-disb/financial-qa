<template>
  <div class="message-row" :class="[message.role]">
    <!-- AI 头像 -->
    <div class="avatar" v-if="message.role === 'assistant'">
      <div class="avatar-icon ai-avatar">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 2L2 7l10 5 10-5-10-5z" />
          <path d="M2 17l10 5 10-5" />
          <path d="M2 12l10 5 10-5" />
        </svg>
      </div>
    </div>

    <div class="message-body">
      <!-- 用户头像（右侧） -->
      <div class="user-header" v-if="message.role === 'user'">
        <span class="user-name">我</span>
        <div class="avatar-icon user-avatar">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
            <circle cx="12" cy="7" r="4" />
          </svg>
        </div>
      </div>

      <!-- 附件显示 -->
      <div class="attached-files" v-if="message.files && message.files.length > 0">
        <div class="attached-file" v-for="(file, idx) in message.files" :key="idx">
          <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <path d="M14 2v6h6" />
          </svg>
          <span>{{ file.name }}</span>
        </div>
      </div>

      <!-- 深度思考展开区 -->
      <div
        class="thinking-section"
        v-if="message.thinkingProcess && showThinking"
      >
        <button class="thinking-toggle" @click="thinkingExpanded = !thinkingExpanded">
          <svg
            viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"
            :class="{ rotated: thinkingExpanded }"
          >
            <path d="M9 18l6-6-6-6" />
          </svg>
          <span>{{ thinkingExpanded ? '收起思考过程' : '查看思考过程' }}</span>
          <span class="thinking-badge">深度思考</span>
        </button>
        <div class="thinking-content" v-show="thinkingExpanded">
          <pre>{{ message.thinkingProcess }}</pre>
        </div>
      </div>

      <!-- 消息内容气泡 -->
      <div class="bubble" :class="[message.role]">
        <!-- 用户消息 -->
        <div v-if="message.role === 'user'" class="user-content">{{ message.content }}</div>

        <!-- AI 消息（Markdown 渲染） -->
        <div
          v-else
          class="ai-content markdown-body"
          v-html="renderedContent"
          :class="{ 'typing-cursor': isStreaming }"
        />
      </div>

      <!-- 引用来源 -->
      <div class="sources" v-if="message.sources && message.sources.length > 0 && !isStreaming">
        <div class="sources-label">
          <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
            <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
          </svg>
          <span>引用来源</span>
        </div>
        <div class="source-tags">
          <span class="source-tag" v-for="(src, idx) in message.sources" :key="idx">
            {{ src.doc }}{{ src.page ? ` · 第${src.page}页` : '' }}
          </span>
        </div>
      </div>
    </div>

    <!-- 用户头像（移动端占位） -->
    <div class="avatar" v-if="message.role === 'user'">
      <div class="avatar-icon user-avatar">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
          <circle cx="12" cy="7" r="4" />
        </svg>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { marked } from 'marked'

const props = defineProps({
  message: {
    type: Object,
    required: true
  }
})

const showThinking = ref(true)
const thinkingExpanded = ref(false)

const isStreaming = computed(() => {
  return props.message._streaming === true
})

const renderedContent = computed(() => {
  if (!props.message.content) return ''
  return marked(props.message.content, { breaks: true, gfm: true })
})
</script>

<style scoped>
.message-row {
  display: flex;
  gap: 12px;
  margin-bottom: 24px;
  max-width: var(--content-max-width);
  margin-left: auto;
  margin-right: auto;
  padding: 0 16px;
}

.message-row.user {
  flex-direction: row-reverse;
}

.avatar-icon {
  width: 34px;
  height: 34px;
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.ai-avatar {
  background: linear-gradient(135deg, #4D6BFE 0%, #6366F1 100%);
  color: white;
}

.user-avatar {
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
}

.message-body {
  flex: 1;
  min-width: 0;
  max-width: calc(100% - 46px);
}

.user-header {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-bottom: 6px;
}

.user-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-secondary);
}

.attached-files {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}

.attached-file {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  background: var(--color-primary-light);
  color: var(--color-primary);
  border-radius: var(--radius-sm);
  font-size: 12px;
}

.bubble {
  padding: 12px 16px;
  border-radius: var(--radius-lg);
  font-size: 14px;
  line-height: 1.7;
  word-wrap: break-word;
}

.bubble.user {
  background: var(--color-bg-user-bubble);
  border-top-right-radius: 4px;
  margin-left: auto;
  max-width: 80%;
}

.bubble.assistant {
  background: transparent;
  padding: 4px 0;
}

.user-content {
  white-space: pre-wrap;
}

.ai-content {
  color: var(--color-text-primary);
}

/* 思考过程 */
.thinking-section {
  margin-bottom: 8px;
  border-radius: var(--radius-md);
  overflow: hidden;
  border: 1px solid rgba(245, 158, 11, 0.2);
  background: var(--color-bg-thinking);
}

.thinking-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 8px 12px;
  font-size: 12.5px;
  color: #92400E;
  background: transparent;
  transition: background var(--transition-fast);
}

.thinking-toggle:hover {
  background: rgba(245, 158, 11, 0.06);
}

.thinking-toggle svg {
  transition: transform var(--transition-fast);
}

.thinking-toggle svg.rotated {
  transform: rotate(90deg);
}

.thinking-badge {
  margin-left: auto;
  font-size: 10px;
  padding: 2px 7px;
  background: rgba(245, 158, 11, 0.15);
  color: #92400E;
  border-radius: var(--radius-full);
  font-weight: 500;
}

.thinking-content {
  padding: 0 12px 12px;
}

.thinking-content pre {
  font-size: 12.5px;
  line-height: 1.6;
  color: #78350F;
  white-space: pre-wrap;
  word-wrap: break-word;
  font-family: inherit;
  background: transparent;
  margin: 0;
}

/* 引用来源 */
.sources {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--color-border-light);
}

.sources-label {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  color: var(--color-text-tertiary);
  margin-bottom: 6px;
  font-weight: 500;
}

.source-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.source-tag {
  font-size: 11.5px;
  padding: 3px 9px;
  background: var(--color-bg-sidebar);
  color: var(--color-text-secondary);
  border-radius: var(--radius-full);
  border: 1px solid var(--color-border-light);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.source-tag:hover {
  background: var(--color-primary-light);
  color: var(--color-primary);
  border-color: rgba(77, 107, 254, 0.2);
}
</style>
