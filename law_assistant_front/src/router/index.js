import Vue from 'vue'
import VueRouter from 'vue-router'
import { getToken, getUsername } from '@/utils/auth'

Vue.use(VueRouter)

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    meta: { title: '登录' }
  },
  {
    path: '/chat',
    name: 'Chat',
    component: () => import('@/views/Chat.vue'),
    meta: { title: '法律咨询', requiresAuth: true }
  },
  // 合同智能审查：任务列表与任务详情
  {
    path: '/review',
    name: 'Review',
    component: () => import('@/views/Review.vue'),
    meta: { title: '合同审查', requiresAuth: true }
  },
  {
    path: '/review/:id',
    name: 'ReviewDetail',
    component: () => import('@/views/ReviewDetail.vue'),
    meta: { title: '合同审查详情', requiresAuth: true }
  },
  {
    path: '/admin',
    name: 'Admin',
    component: () => import('@/views/Admin.vue'),
    meta: { title: '文档管理', requiresAuth: true, requiresAdmin: true }
  },
  { path: '/', redirect: '/chat' },
  { path: '*', redirect: '/chat' }
]

const router = new VueRouter({
  mode: 'hash',
  base: process.env.BASE_URL,
  routes
})

// 全局导航守卫：未登录直接访问受保护页面时跳转到登录页
router.beforeEach((to, from, next) => {
  if (to.meta.title) {
    document.title = to.meta.title
  }

  const token = getToken()
  const username = getUsername()

  // 需要登录的页面
  if (to.meta.requiresAuth && !token) {
    next({ path: '/login', query: { redirect: to.fullPath } })
    return
  }

  // 仅管理员可访问的页面
  if (to.meta.requiresAdmin && username !== 'admin') {
    next({ path: '/chat' })
    return
  }

  // 已登录用户访问登录页时跳转到首页
  if (to.path === '/login' && token) {
    next({ path: username === 'admin' ? '/admin' : '/chat' })
    return
  }

  next()
})

export default router
