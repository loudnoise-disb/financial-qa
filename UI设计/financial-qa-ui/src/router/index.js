import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'home',
    component: () => import('../components/chat/NewChatPage.vue')
  },
  {
    path: '/chat/:id',
    name: 'chat',
    component: () => import('../components/chat/ChatPage.vue'),
    props: true
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
