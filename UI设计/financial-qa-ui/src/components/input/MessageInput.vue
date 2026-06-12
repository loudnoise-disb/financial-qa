<template>
  <div class="message-input-wrapper">
    <!-- 文件预览区 -->
    <div class="files-preview" v-if="attachedFiles.length > 0">
      <div class="file-tag" v-for="(file, idx) in attachedFiles" :key="idx">
        <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <path d="M14 2v6h6" />
        </svg>
        <span class="file-name">{{ file.name }}</span>
        <button class="file-remove" @click="removeFile(idx)">
          <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.5">
            <path d="M18 6L6 18M6 6l12 12" />
          </svg>
        </button>
      </div>
    </div>

    <!-- 输入区域 -->
    <div class="input-area">
      <textarea
        ref="textareaRef"
        v-model="inputText"
        class="input-textarea"
        :placeholder="placeholder"
        rows="1"
        @keydown="handleKeydown"
        @input="autoResize"
        @paste="handlePaste"
        @drop.prevent="handleDrop"
        @dragover.prevent
      />

      <div class="input-toolbar">
        <div class="toolbar-left">
          <!-- 深度思考开关 -->
          <button
            class="toolbar-btn"
            :class="{ active: deepThinkingEnabled }"
            @click="toggleDeepThinking"
            title="深度思考"
          >
            <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8">
              <path d="M9.663 17h4.674M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
            </svg>
            <span>深度思考</span>
          </button>

          <!-- 附件上传 -->
          <button class="toolbar-btn" @click="triggerFileInput" title="上传文件">
            <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8">
              <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
            </svg>
          </button>
          <input
            ref="fileInputRef"
            type="file"
            multiple
            accept=".pdf,.doc,.docx,.xls,.xlsx,.txt,.csv"
            style="display: none"
            @change="handleFileSelect"
          />
        </div>

        <div class="toolbar-right">
          <!-- 发送按钮 -->
          <button
            class="send-btn"
            :class="{ active: canSend }"
            :disabled="!canSend"
            @click="handleSend"
            title="发送消息"
          >
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.5">
              <path d="M12 19V5M5 12l7-7 7 7" />
            </svg>
          </button>
        </div>
      </div>
    </div>

    <div class="input-hint" v-if="showHint">
      金融智能体系统协作问答 · 支持 PDF / Word / Excel 文件上传
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted } from 'vue'
import { useChat } from '../../composables/useChat.js'

const props = defineProps({
  placeholder: {
    type: String,
    default: '给金融智能体发送消息'
  },
  showHint: {
    type: Boolean,
    default: false
  },
  autofocus: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['send'])

const { deepThinkingEnabled, toggleDeepThinking } = useChat()

const inputText = ref('')
const attachedFiles = ref([])
const textareaRef = ref(null)
const fileInputRef = ref(null)

const canSend = computed(() => {
  return inputText.value.trim().length > 0 || attachedFiles.value.length > 0
})

function autoResize() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 160) + 'px'
}

function handleKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    handleSend()
  }
}

function handleSend() {
  if (!canSend.value) return
  const content = inputText.value.trim()
  const files = [...attachedFiles.value]

  emit('send', content, files)

  inputText.value = ''
  attachedFiles.value = []
  nextTick(() => {
    autoResize()
  })
}

function triggerFileInput() {
  fileInputRef.value?.click()
}

function handleFileSelect(e) {
  const files = Array.from(e.target.files || [])
  attachedFiles.value.push(...files)
  e.target.value = ''
}

function handleDrop(e) {
  const files = Array.from(e.dataTransfer?.files || [])
  attachedFiles.value.push(...files)
}

function handlePaste(e) {
  const items = Array.from(e.clipboardData?.items || [])
  const fileItems = items.filter(item => item.kind === 'file')
  fileItems.forEach(item => {
    const file = item.getAsFile()
    if (file) attachedFiles.value.push(file)
  })
}

function removeFile(index) {
  attachedFiles.value.splice(index, 1)
}

onMounted(() => {
  if (props.autofocus) {
    nextTick(() => textareaRef.value?.focus())
  }
})
</script>

<style scoped>
.message-input-wrapper {
  width: 100%;
  max-width: var(--content-max-width);
  margin: 0 auto;
}

.files-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0 4px 8px;
}

.file-tag {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  background: var(--color-primary-light);
  color: var(--color-primary);
  border-radius: var(--radius-full);
  font-size: 12px;
}

.file-name {
  max-width: 120px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.file-remove {
  color: var(--color-primary);
  display: flex;
  align-items: center;
  padding: 1px;
  border-radius: 50%;
  transition: background var(--transition-fast);
}

.file-remove:hover {
  background: rgba(77, 107, 254, 0.15);
}

.input-area {
  background: var(--color-bg-input);
  border: 1.5px solid var(--color-border);
  border-radius: var(--radius-xl);
  padding: 14px 18px 8px;
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
}

.input-area:focus-within {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px rgba(77, 107, 254, 0.08);
}

.input-textarea {
  width: 100%;
  background: transparent;
  border: none;
  outline: none;
  resize: none;
  font-size: 14px;
  line-height: 1.6;
  color: var(--color-text-primary);
  min-height: 24px;
  max-height: 160px;
  font-family: inherit;
}

.input-textarea::placeholder {
  color: var(--color-text-tertiary);
}

.input-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 6px;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 4px;
}

.toolbar-btn {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
  font-size: 12.5px;
  transition: all var(--transition-fast);
  border: 1px solid transparent;
}

.toolbar-btn:hover {
  background: var(--color-bg-hover);
  color: var(--color-text-primary);
}

.toolbar-btn.active {
  color: var(--color-primary);
  background: var(--color-primary-light);
  border-color: rgba(77, 107, 254, 0.2);
}

.toolbar-right {
  display: flex;
  align-items: center;
}

.send-btn {
  width: 34px;
  height: 34px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--color-border);
  color: white;
  transition: all var(--transition-fast);
}

.send-btn.active {
  background: var(--color-primary);
}

.send-btn.active:hover {
  background: var(--color-primary-hover);
  transform: scale(1.05);
}

.send-btn:disabled {
  cursor: not-allowed;
}

.input-hint {
  text-align: center;
  font-size: 11.5px;
  color: var(--color-text-tertiary);
  padding-top: 10px;
}
</style>
