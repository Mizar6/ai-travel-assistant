import type { TripPlan } from '@/types'

const HISTORY_KEY = 'tripstar.trip.history'
const MAX_RECORDS = 20

export interface TripHistoryRecord {
  id: string
  savedAt: string
  city: string
  start_date: string
  end_date: string
  days: number
  travelers: number
  total_budget: number
  per_person_budget: number
  plan: TripPlan
}

export const loadTripHistory = (): TripHistoryRecord[] => {
  try {
    const raw = window.localStorage.getItem(HISTORY_KEY)
    if (!raw) return []
    const data = JSON.parse(raw)
    return Array.isArray(data) ? (data as TripHistoryRecord[]) : []
  } catch (error) {
    console.warn('读取行程历史失败:', error)
    return []
  }
}

const persistHistory = (records: TripHistoryRecord[]) => {
  try {
    window.localStorage.setItem(HISTORY_KEY, JSON.stringify(records.slice(0, MAX_RECORDS)))
  } catch (error) {
    console.warn('保存行程历史失败:', error)
  }
}

export const saveTripToHistory = (plan: TripPlan): void => {
  try {
    const records = loadTripHistory()
    const identity = `${plan.city}-${plan.start_date}`
    const filtered = records.filter((item) => `${item.city}-${item.start_date}` !== identity)
    const record: TripHistoryRecord = {
      id: `${identity}-${Date.now()}`,
      savedAt: new Date().toISOString(),
      city: plan.city,
      start_date: plan.start_date,
      end_date: plan.end_date,
      days: plan.days?.length || 0,
      travelers: plan.travelers || 1,
      total_budget: plan.total_budget || 0,
      per_person_budget: plan.per_person_budget || 0,
      plan,
    }
    persistHistory([record, ...filtered])
  } catch (error) {
    console.warn('写入行程历史失败:', error)
  }
}

export const removeTripHistory = (id: string): void => {
  const records = loadTripHistory().filter((item) => item.id !== id)
  persistHistory(records)
}

export const clearTripHistory = (): void => {
  try {
    window.localStorage.removeItem(HISTORY_KEY)
  } catch (error) {
    console.warn('清空行程历史失败:', error)
  }
}
