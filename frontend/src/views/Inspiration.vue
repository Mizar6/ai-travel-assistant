<template>
  <div class="inspiration-page">
    <NavBar @brand-click="goHome" />

    <main class="inspiration-shell">
      <header class="page-head">
        <p class="page-eyebrow">TRAVEL INSPIRATION</p>
        <h1>旅行灵感</h1>
        <p class="page-desc">不知道去哪儿？先看看这些目的地，再让 AI 根据你的时间、人数和预算生成行程。</p>
      </header>

      <section class="destination-grid">
        <article v-for="item in destinations" :key="item.name" class="destination-card">
          <div class="destination-visual" :style="{ background: item.gradient }">
            <span>{{ item.icon }}</span>
          </div>
          <div class="destination-body">
            <div class="destination-head">
              <h2>{{ item.name }}</h2>
              <span class="days-badge">{{ item.days }} 天</span>
            </div>
            <p class="destination-desc">{{ item.description }}</p>
            <div class="tags">
              <span v-for="tag in item.tags" :key="tag">{{ tag }}</span>
            </div>
            <p class="best-season">最佳季节：{{ item.bestSeason }}</p>
            <button type="button" class="plan-btn" @click="planTrip(item)">用 AI 规划{{ item.name }}</button>
          </div>
        </article>
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import NavBar from '@/components/NavBar.vue'

interface DestinationInspiration {
  name: string
  icon: string
  days: number
  description: string
  tags: string[]
  bestSeason: string
  gradient: string
  prompt: string
}

const router = useRouter()

const destinations: DestinationInspiration[] = [
  {
    name: '杭州',
    icon: '杭',
    days: 3,
    description: '西湖、灵隐寺、龙井茶园，适合慢节奏看风景和吃当地菜。',
    tags: ['自然风光', '美食', '慢游'],
    bestSeason: '春季、秋季',
    gradient: 'linear-gradient(135deg, #2f5d62, #7fb7a6)',
    prompt: '我想去杭州旅行，帮我规划一个3天左右的行程，喜欢自然风光和美食。',
  },
  {
    name: '成都',
    icon: '成',
    days: 4,
    description: '火锅、茶馆、熊猫基地和周边古镇，节奏可以放松一点。',
    tags: ['美食', '休闲', '熊猫'],
    bestSeason: '春季、秋季',
    gradient: 'linear-gradient(135deg, #6b3f2a, #c58b58)',
    prompt: '我想去成都旅行，帮我规划一个4天左右的行程，喜欢美食和休闲。',
  },
  {
    name: '北京',
    icon: '京',
    days: 4,
    description: '故宫、长城、博物馆和胡同，适合历史文化与亲子出行。',
    tags: ['历史文化', '亲子', '博物馆'],
    bestSeason: '春季、秋季',
    gradient: 'linear-gradient(135deg, #4a2f4f, #a4677a)',
    prompt: '我想去北京旅行，帮我规划一个4天左右的行程，带老人和小孩，希望轻松一点。',
  },
  {
    name: '西安',
    icon: '安',
    days: 3,
    description: '兵马俑、古城墙、回民街，历史感和烟火气都很足。',
    tags: ['历史', '美食', '古城'],
    bestSeason: '春季、秋季',
    gradient: 'linear-gradient(135deg, #5a4220, #b08a4f)',
    prompt: '我想去西安旅行，帮我规划一个3天左右的行程，喜欢历史文化和美食。',
  },
  {
    name: '厦门',
    icon: '厦',
    days: 3,
    description: '鼓浪屿、环岛路、沙坡尾，适合海边散步和亲子出游。',
    tags: ['海岛', '文艺', '亲子'],
    bestSeason: '春季、秋季',
    gradient: 'linear-gradient(135deg, #24566b, #6fb3c8)',
    prompt: '我想去厦门旅行，帮我规划一个3天左右的行程，喜欢海边和文艺小店。',
  },
  {
    name: '大理',
    icon: '理',
    days: 4,
    description: '洱海、古城、苍山和周边小镇，适合放慢节奏住几天。',
    tags: ['洱海', '慢生活', '摄影'],
    bestSeason: '春季、秋季',
    gradient: 'linear-gradient(135deg, #2b4c6f, #8fb6d9)',
    prompt: '我想去大理旅行，帮我规划一个4天左右的行程，喜欢洱海和慢生活。',
  },
]

const goHome = () => {
  router.push('/')
}

const planTrip = (item: DestinationInspiration) => {
  router.push({ path: '/', query: { prompt: item.prompt } })
}
</script>

<style scoped>
.inspiration-page {
  min-height: 100vh;
  padding: 104px 0 48px;
  color: #ecf3fa;
  background:
    radial-gradient(circle at 12% 8%, rgba(213, 174, 106, 0.1), transparent 32%),
    radial-gradient(circle at 88% 14%, rgba(74, 126, 168, 0.15), transparent 36%),
    linear-gradient(180deg, #0d171d 0%, #142430 58%, #0f1a22 100%);
}

.inspiration-shell {
  width: min(1040px, calc(100% - 32px));
  margin: 0 auto;
}

.page-head {
  margin-bottom: 26px;
}

.page-eyebrow {
  margin: 0 0 8px;
  color: #d9b56d;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.18em;
}

.page-head h1 {
  margin: 0;
  color: #f4f8fc;
  font-size: 30px;
  font-weight: 700;
}

.page-desc {
  margin: 10px 0 0;
  max-width: 620px;
  color: rgba(236, 243, 250, 0.62);
  font-size: 14px;
  line-height: 1.7;
}

.destination-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.destination-card {
  display: flex;
  min-height: 220px;
  overflow: hidden;
  border: 1px solid rgba(213, 174, 106, 0.18);
  border-radius: 18px;
  background: rgba(10, 20, 28, 0.72);
  box-shadow: 0 14px 40px rgba(0, 0, 0, 0.22);
}

.destination-visual {
  display: flex;
  flex: 0 0 104px;
  align-items: center;
  justify-content: center;
  color: rgba(255, 255, 255, 0.88);
  font-size: 38px;
  font-weight: 700;
}

.destination-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  padding: 16px;
}

.destination-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.destination-head h2 {
  margin: 0;
  color: #f4f8fc;
  font-size: 19px;
  font-weight: 600;
}

.days-badge {
  flex: 0 0 auto;
  padding: 3px 9px;
  border: 1px solid rgba(213, 174, 106, 0.3);
  border-radius: 999px;
  color: #e8d6b3;
  font-size: 11px;
}

.destination-desc {
  margin: 8px 0 10px;
  color: rgba(236, 243, 250, 0.64);
  font-size: 12px;
  line-height: 1.7;
}

.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tags span {
  padding: 3px 8px;
  border-radius: 6px;
  color: rgba(236, 243, 250, 0.72);
  font-size: 11px;
  background: rgba(255, 255, 255, 0.06);
}

.best-season {
  margin: 10px 0 12px;
  color: rgba(236, 243, 250, 0.42);
  font-size: 11px;
}

.plan-btn {
  align-self: flex-start;
  margin-top: auto;
  padding: 9px 14px;
  border: 0;
  border-radius: 10px;
  color: #17232c;
  font-size: 12px;
  font-weight: 700;
  background: linear-gradient(135deg, #e8c98f, #d5ae6a);
  cursor: pointer;
}

.plan-btn:hover {
  filter: brightness(1.05);
}

@media (max-width: 760px) {
  .inspiration-page {
    padding-top: 88px;
  }

  .destination-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 520px) {
  .destination-card {
    flex-direction: column;
  }

  .destination-visual {
    flex: 0 0 88px;
  }
}
</style>
