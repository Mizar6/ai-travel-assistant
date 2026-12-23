import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import Antd from 'ant-design-vue'
import 'ant-design-vue/dist/reset.css'
import './styles/global.css'
import App from './App.vue'
import { i18n } from './i18n'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'ChatHome',
      component: () => import('./views/ChatHome.vue')
    },
    {
      path: '/result',
      name: 'Result',
      component: () => import('./views/Result.vue')
    },
    {
      path: '/history',
      name: 'History',
      component: () => import('./views/History.vue')
    },
    {
      path: '/inspiration',
      name: 'Inspiration',
      component: () => import('./views/Inspiration.vue')
    },
    {
      // 兼容之前 React 版跳转过来的 /plan，避免未知路由导致白屏
      path: '/plan',
      redirect: () => {
        try {
          const plan = window.localStorage.getItem('tripstar.chat.plan')
          if (plan && plan !== 'null') {
            window.sessionStorage.setItem('tripPlan', plan)
          }
        } catch {
          // 忽略浏览器存储异常
        }
        return '/result'
      }
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/'
    }
  ]
})

const app = createApp(App)

app.use(router)
app.use(Antd)
app.use(i18n)

app.mount('#app')

