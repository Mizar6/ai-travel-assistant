<template>
  <div class="history-page">
    <NavBar @brand-click="goHome" />

    <main class="history-shell">
      <header class="page-head">
        <p class="page-eyebrow">TRIP HISTORY</p>
        <h1>行程历史</h1>
        <p class="page-desc">这里保存最近生成的行程单，点击任意一条可以继续查看或微调。</p>
      </header>

      <section v-if="records.length" class="history-list">
        <article v-for="record in records" :key="record.id" class="history-card">
          <div class="history-main">
            <div class="history-title-row">
              <h2>{{ record.city }} · {{ record.days }} 天</h2>
              <span class="history-date">{{ record.start_date }} ~ {{ record.end_date }}</span>
            </div>
            <div class="history-facts">
              <span>{{ record.travelers }} 人</span>
              <span>总预算 ¥{{ formatMoney(record.total_budget) }}</span>
              <span>人均 ¥{{ formatMoney(record.per_person_budget) }}</span>
              <span>保存于 {{ formatSavedAt(record.savedAt) }}</span>
            </div>
          </div>
          <div class="history-actions">
            <button type="button" class="btn-primary" @click="openRecord(record)">查看</button>
            <button type="button" class="btn-ghost" @click="removeRecord(record)">删除</button>
          </div>
        </article>
      </section>

      <section v-else class="empty-state">
        <div class="empty-mark" aria-hidden="true">✈</div>
        <h2>还没有保存的行程</h2>
        <p>去首页告诉 AI 你的旅行需求，生成第一份行程单吧。</p>
        <router-link class="btn-primary" to="/">去规划行程</router-link>
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import NavBar from '@/components/NavBar.vue'
import {
  loadTripHistory,
  removeTripHistory,
  type TripHistoryRecord,
} from '@/services/tripHistory'

const router = useRouter()
const records = ref<TripHistoryRecord[]>([])

const loadRecords = () => {
  records.value = loadTripHistory()
}

const goHome = () => {
  router.push('/')
}

const openRecord = (record: TripHistoryRecord) => {
  sessionStorage.setItem('tripPlan', JSON.stringify(record.plan))
  router.push('/result')
}

const removeRecord = (record: TripHistoryRecord) => {
  if (!window.confirm(`确定删除「${record.city} · ${record.start_date}」这份行程吗？`)) return
  removeTripHistory(record.id)
  loadRecords()
}

const formatMoney = (value: number) => {
  return Number(value || 0).toFixed(0)
}

const formatSavedAt = (value: string) => {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return `${date.getMonth() + 1}月${date.getDate()}日`
}

onMounted(loadRecords)
</script>

<style scoped>
.history-page {
  min-height: 100vh;
  padding: 104px 0 48px;
  color: #ecf3fa;
  background:
    radial-gradient(circle at 14% 6%, rgba(213, 174, 106, 0.1), transparent 32%),
    radial-gradient(circle at 86% 16%, rgba(74, 126, 168, 0.14), transparent 36%),
    linear-gradient(180deg, #0d171d 0%, #142430 58%, #0f1a22 100%);
}

.history-shell {
  width: min(900px, calc(100% - 32px));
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
  color: rgba(236, 243, 250, 0.62);
  font-size: 14px;
  line-height: 1.7;
}

.history-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.history-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 18px 20px;
  border: 1px solid rgba(213, 174, 106, 0.2);
  border-radius: 16px;
  background: rgba(10, 20, 28, 0.7);
  box-shadow: 0 14px 40px rgba(0, 0, 0, 0.2);
}

.history-main {
  min-width: 0;
}

.history-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
}

.history-title-row h2 {
  margin: 0;
  color: #f4f8fc;
  font-size: 18px;
  font-weight: 600;
}

.history-date {
  color: rgba(236, 243, 250, 0.45);
  font-size: 12px;
}

.history-facts {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  margin-top: 8px;
  color: rgba(236, 243, 250, 0.62);
  font-size: 12px;
}

.history-actions {
  display: flex;
  flex: 0 0 auto;
  gap: 8px;
}

.btn-primary,
.btn-ghost {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 36px;
  padding: 0 14px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
}

.btn-primary {
  border: 0;
  color: #17232c;
  background: linear-gradient(135deg, #e8c98f, #d5ae6a);
}

.btn-ghost {
  border: 1px solid rgba(236, 243, 250, 0.16);
  color: rgba(236, 243, 250, 0.7);
  background: transparent;
}

.btn-ghost:hover {
  border-color: rgba(236, 243, 250, 0.34);
  color: #f4f8fc;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 360px;
  padding: 30px;
  border: 1px dashed rgba(213, 174, 106, 0.28);
  border-radius: 18px;
  text-align: center;
  background: rgba(10, 20, 28, 0.45);
}

.empty-mark {
  color: #d9b56d;
  font-size: 30px;
}

.empty-state h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
}

.empty-state p {
  margin: 0 0 8px;
  color: rgba(236, 243, 250, 0.55);
  font-size: 13px;
}

@media (max-width: 640px) {
  .history-page {
    padding-top: 88px;
  }

  .history-card {
    flex-direction: column;
    align-items: stretch;
  }

  .history-actions {
    justify-content: flex-end;
  }
}
</style>
