<template>
  <aside class="sidebar" :class="{ collapsed: sidebarCollapsed }">
    <!-- 侧边栏展开状态 -->
    <div class="sidebar-inner" v-show="!sidebarCollapsed">
      <!-- 顶部 Logo 和新建对话 -->
      <div class="sidebar-header">
        <div class="logo-area" @click="goHome">
          <div class="logo-icon">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M12 2L2 7l10 5 10-5-10-5z" />
              <path d="M2 17l10 5 10-5" />
              <path d="M2 12l10 5 10-5" />
            </svg>
          </div>
          <span class="logo-text">金融智能问答</span>
        </div>
        <button class="new-chat-btn" @click="goHome" title="新建对话">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 5v14M5 12h14" />
          </svg>
          <span>新建对话</span>
        </button>
      </div>

      <!-- 历史会话列表 -->
      <div class="sessions-area">
        <div class="sessions-label">历史对话</div>
        <div class="sessions-list">
          <div
            v-for="session in sortedSessions"
            :key="session.id"
            class="session-item"
            :class="{ active: session.id === currentSessionId }"
            @click="switchSession(session.id)"
          >
            <div class="session-icon">
              <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              </svg>
            </div>
            <span class="session-title">{{ session.title }}</span>
            <div class="session-actions" @click.stop>
              <button class="session-delete" @click="deleteSession(session.id)" title="删除">
                <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8">
                  <path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6h14z" />
                </svg>
              </button>
            </div>
          </div>
          <div v-if="sortedSessions.length === 0" class="sessions-empty">
            暂无对话记录
          </div>
        </div>
      </div>

      <!-- 底部折叠按钮 -->
      <div class="sidebar-footer">
        <button class="collapse-btn" @click="toggleSidebar" title="折叠侧边栏">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M11 19l-7-7 7-7M18 19l-7-7 7-7" />
          </svg>
          <span>收起侧边栏</span>
        </button>
      </div>
    </div>

    <!-- 侧边栏折叠状态 -->
    <div class="sidebar-collapsed" v-show="sidebarCollapsed">
      <button class="expand-btn" @click="toggleSidebar" title="展开侧边栏">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M13 5l7 7-7 7M6 5l7 7-7 7" />
        </svg>
      </button>
      <button class="collapsed-new-chat" @click="goHome" title="新建对话">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 5v14M5 12h14" />
        </svg>
      </button>
      <div class="collapsed-sessions">
        <div
          v-for="session in sortedSessions"
          :key="session.id"
          class="collapsed-session-dot"
          :class="{ active: session.id === currentSessionId }"
          @click="switchSession(session.id)"
          :title="session.title"
        />
      </div>
    </div>
  </aside>
</template>

<script setup>
import { onMounted } from 'vue'
import { useChat } from '../../composables/useChat.js'

const {
  currentSessionId,
  sortedSessions,
  sidebarCollapsed,
  switchSession,
  deleteSession,
  goHome,
  toggleSidebar,
  loadSessions
} = useChat()

onMounted(() => {
  loadSessions()
})
</script>

<style scoped>
.sidebar {
  width: var(--sidebar-width);
  height: 100%;
  background: var(--color-bg-sidebar);
  border-right: 1px solid var(--color-border-light);
  display: flex;
  flex-direction: column;
  transition: width var(--transition-normal);
  flex-shrink: 0;
  overflow: hidden;
}

.sidebar.collapsed {
  width: var(--sidebar-collapsed-width);
}

.sidebar-inner {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: var(--sidebar-width);
}

/* 顶部区域 */
.sidebar-header {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  border-bottom: 1px solid var(--color-border-light);
}

.logo-area {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  padding: 4px 0;
}

.logo-icon {
  width: 32px;
  height: 32px;
  background: var(--color-primary);
  border-radius: var(--radius-sm);
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
  flex-shrink: 0;
}

.logo-text {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.new-chat-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  padding: 9px 0;
  background: var(--color-primary);
  color: white;
  border-radius: var(--radius-md);
  font-size: 13.5px;
  font-weight: 500;
  transition: background var(--transition-fast);
}

.new-chat-btn:hover {
  background: var(--color-primary-hover);
}

/* 会话列表 */
.sessions-area {
  flex: 1;
  overflow-y: auto;
  padding: 12px 10px;
}

.sessions-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  padding: 4px 8px 8px;
}

.sessions-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.session-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: background var(--transition-fast);
  position: relative;
}

.session-item:hover {
  background: var(--color-bg-hover);
}

.session-item.active {
  background: var(--color-bg-active);
}

.session-icon {
  color: var(--color-text-tertiary);
  flex-shrink: 0;
  display: flex;
  align-items: center;
}

.session-item.active .session-icon {
  color: var(--color-primary);
}

.session-title {
  flex: 1;
  font-size: 13px;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.session-actions {
  opacity: 0;
  transition: opacity var(--transition-fast);
}

.session-item:hover .session-actions {
  opacity: 1;
}

.session-delete {
  color: var(--color-text-tertiary);
  padding: 2px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  transition: color var(--transition-fast), background var(--transition-fast);
}

.session-delete:hover {
  color: var(--color-error);
  background: rgba(239, 68, 68, 0.08);
}

.sessions-empty {
  padding: 24px 12px;
  text-align: center;
  color: var(--color-text-tertiary);
  font-size: 13px;
}

/* 底部 */
.sidebar-footer {
  padding: 12px 16px;
  border-top: 1px solid var(--color-border-light);
}

.collapse-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 10px;
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  font-size: 13px;
  transition: background var(--transition-fast), color var(--transition-fast);
}

.collapse-btn:hover {
  background: var(--color-bg-hover);
  color: var(--color-text-primary);
}

/* 折叠状态 */
.sidebar-collapsed {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 16px 0;
  height: 100%;
}

.expand-btn {
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  transition: background var(--transition-fast);
}

.expand-btn:hover {
  background: var(--color-bg-hover);
  color: var(--color-text-primary);
}

.collapsed-new-chat {
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-primary);
  color: white;
  border-radius: var(--radius-sm);
  transition: background var(--transition-fast);
}

.collapsed-new-chat:hover {
  background: var(--color-primary-hover);
}

.collapsed-sessions {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  flex: 1;
  overflow-y: auto;
  padding: 8px 0;
}

.collapsed-session-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-border);
  cursor: pointer;
  transition: background var(--transition-fast), transform var(--transition-fast);
}

.collapsed-session-dot:hover {
  background: var(--color-text-secondary);
  transform: scale(1.3);
}

.collapsed-session-dot.active {
  background: var(--color-primary);
  transform: scale(1.3);
}
</style>
