<template>
  <div class="chat-home">
    <NavBar @brand-click="focusInput" />

    <main class="chat-shell">
      <section class="chat-panel" :aria-label="t('chatHome.status')">
        <div class="chat-topline">
          <div class="chat-status">
            <span class="status-dot" aria-hidden="true"></span>
            <span>{{ t('chatHome.status') }}</span>
          </div>
          <button type="button" class="clear-btn" :disabled="loading || messages.length === 0" @click="clearConversation">
            {{ t('chatHome.clear') }}
          </button>
        </div>

        <div ref="messagesRef" class="chat-messages" role="log" aria-live="polite">
          <div v-if="messages.length === 0" class="chat-welcome">
            <div class="welcome-mark" aria-hidden="true">✦</div>
            <p>{{ t('chatHome.welcome') }}</p>
          </div>

          <div
            v-for="(msg, idx) in messages"
            :key="`message-${idx}`"
            class="message-row"
            :class="msg.role"
          >
            <div class="message-bubble">{{ msg.content }}</div>
          </div>

          <div v-if="loading" class="message-row assistant">
            <div class="message-bubble typing" :aria-label="t('chatHome.thinking')">
              <span class="typing-dot"></span>
              <span class="typing-dot"></span>
              <span class="typing-dot"></span>
            </div>
          </div>

          <div v-if="currentPlan" class="plan-card">
            <div class="plan-card-head">
              <div>
                <p class="plan-label">{{ t('chatHome.planLabel') }}</p>
                <h2 class="plan-title">{{ currentPlan.city }} · {{ currentPlan.days?.length || 0 }} {{ t('chatHome.daysUnit') }}</h2>
              </div>
              <button type="button" class="plan-open" @click="openResult">
                {{ t('chatHome.viewPlan') }}
              </button>
            </div>
            <dl class="plan-meta">
              <div>
                <dt>{{ t('chatHome.dates') }}</dt>
                <dd>{{ currentPlan.start_date }} ~ {{ currentPlan.end_date }}</dd>
              </div>
              <div>
                <dt>{{ t('chatHome.travelers') }}</dt>
                <dd>{{ currentPlan.travelers || 1 }}{{ t('chatHome.peopleUnit') }}</dd>
              </div>
              <div>
                <dt>{{ t('chatHome.totalBudget') }}</dt>
                <dd>¥{{ Number(currentPlan.total_budget || 0).toFixed(0) }}</dd>
              </div>
              <div>
                <dt>{{ t('chatHome.perPerson') }}</dt>
                <dd>¥{{ Number(currentPlan.per_person_budget || 0).toFixed(0) }}</dd>
              </div>
            </dl>
            <div v-if="hotelNames.length" class="plan-line">
              <span>{{ t('chatHome.hotels') }}</span>
              <p>{{ hotelNames.join('、') }}</p>
            </div>
            <div v-if="alternatives.length" class="plan-line">
              <span>{{ t('chatHome.alternatives') }}</span>
              <ul class="plan-alts">
                <li v-for="(item, idx) in alternatives" :key="`alt-${idx}`">
                  {{ item.title }}：{{ item.description }}
                </li>
              </ul>
            </div>
            <p class="plan-hint">{{ t('chatHome.planHint') }}</p>
          </div>
        </div>

        <div v-if="messages.length === 0" class="suggestions">
          <button
            v-for="suggestion in suggestions"
            :key="suggestion.label"
            type="button"
            class="suggestion-chip"
            :disabled="loading"
            @click="send(suggestion.prompt)"
          >
            {{ suggestion.label }}
          </button>
        </div>

        <form class="composer" @submit.prevent="send()">
          <label class="sr-only" for="chat-home-input">{{ t('chatHome.placeholder') }}</label>
          <textarea
            id="chat-home-input"
            ref="inputRef"
            v-model="input"
            class="composer-input"
            rows="1"
            :placeholder="t('chatHome.placeholder')"
            :disabled="loading"
            @keydown.enter.exact.prevent="send()"
          ></textarea>
          <button type="submit" class="composer-send" :disabled="!canSend">
            {{ t('chatHome.send') }}
          </button>
        </form>

        <p class="chat-hint">{{ t('chatHome.hint') }}</p>
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import NavBar from '@/components/NavBar.vue'
import { getRuntimeApiBaseUrl } from '@/services/api'
import { saveTripToHistory } from '@/services/tripHistory'
import type { ChatMessage, TripPlan } from '@/types'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()

const MESSAGES_KEY = 'tripstar.chat.messages'
const SLOTS_KEY = 'tripstar.chat.slots'
const PLAN_KEY = 'tripstar.chat.plan'

const messages = ref<ChatMessage[]>([])
const input = ref('')
const loading = ref(false)
const slots = ref<Record<string, unknown>>({})
const currentPlan = ref<TripPlan | null>(null)
const inputRef = ref<HTMLTextAreaElement | null>(null)
const messagesRef = ref<HTMLElement | null>(null)

const suggestions = computed(() => [
  { label: t('chatHome.suggestion1Label'), prompt: t('chatHome.suggestion1Prompt') },
  { label: t('chatHome.suggestion2Label'), prompt: t('chatHome.suggestion2Prompt') },
  { label: t('chatHome.suggestion3Label'), prompt: t('chatHome.suggestion3Prompt') },
])

const hotelNames = computed(() => {
  const names = new Set<string>()
  for (const day of currentPlan.value?.days || []) {
    if (day.hotel?.name) names.add(day.hotel.name)
  }
  return Array.from(names)
})

const alternatives = computed(() => currentPlan.value?.alternatives || [])

const canSend = computed(() => input.value.trim().length > 0 && !loading.value)

const scrollToBottom = () => {
  nextTick(() => {
    if (messagesRef.value) {
      messagesRef.value.scrollTop = messagesRef.value.scrollHeight
    }
  })
}

const focusInput = () => {
  inputRef.value?.focus()
}

const persistState = () => {
  try {
    window.localStorage.setItem(MESSAGES_KEY, JSON.stringify(messages.value))
    window.localStorage.setItem(SLOTS_KEY, JSON.stringify(slots.value))
    window.localStorage.setItem(PLAN_KEY, JSON.stringify(currentPlan.value))
  } catch (error) {
    console.warn('保存对话状态失败:', error)
  }
}

const restoreState = () => {
  try {
    const storedMessages = window.localStorage.getItem(MESSAGES_KEY)
    const storedSlots = window.localStorage.getItem(SLOTS_KEY)
    const storedPlan = window.localStorage.getItem(PLAN_KEY)
    if (storedMessages) messages.value = JSON.parse(storedMessages) as ChatMessage[]
    if (storedSlots) slots.value = JSON.parse(storedSlots) as Record<string, unknown>
    if (storedPlan) {
      const parsed = JSON.parse(storedPlan)
      currentPlan.value = parsed || null
    }
  } catch (error) {
    console.warn('恢复对话状态失败:', error)
  }
}

const clearConversation = () => {
  messages.value = []
  slots.value = {}
  currentPlan.value = null
  try {
    window.localStorage.removeItem(MESSAGES_KEY)
    window.localStorage.removeItem(SLOTS_KEY)
    window.localStorage.removeItem(PLAN_KEY)
  } catch (error) {
    console.warn('清空对话状态失败:', error)
  }
  focusInput()
}

const openResult = () => {
  if (!currentPlan.value) return
  sessionStorage.setItem('tripPlan', JSON.stringify(currentPlan.value))
  router.push('/result')
}

const send = async (preset?: string) => {
  const text = (preset ?? input.value).trim()
  if (!text || loading.value) return

  messages.value.push({ role: 'user', content: text })
  input.value = ''
  loading.value = true
  scrollToBottom()

  try {
    const response = await axios.post(`${getRuntimeApiBaseUrl()}/api/chat/plan`, {
      message: text,
      history: messages.value.slice(0, -1),
      slots: slots.value,
      current_plan: currentPlan.value,
    })

    if (response.data?.success) {
      messages.value.push({ role: 'assistant', content: response.data.reply })
      if (response.data.slots) slots.value = response.data.slots
      if (response.data.plan) {
        currentPlan.value = response.data.plan as TripPlan
        saveTripToHistory(currentPlan.value)
      }
      if (response.data.needs_more_info) {
        nextTick(() => inputRef.value?.focus())
      }
    } else {
      messages.value.push({ role: 'assistant', content: response.data?.reply || t('chatHome.replyFallback') })
    }
  } catch (error) {
    console.error('Chat error:', error)
    messages.value.push({ role: 'assistant', content: t('chatHome.networkError') })
  } finally {
    loading.value = false
    scrollToBottom()
  }
}

watch([messages, slots, currentPlan], persistState, { deep: true })

onMounted(() => {
  restoreState()
  const presetPrompt = typeof route.query.prompt === 'string' ? route.query.prompt : ''
  if (presetPrompt) {
    input.value = presetPrompt
    nextTick(() => inputRef.value?.focus())
  }
  nextTick(scrollToBottom)
})
</script>

<style scoped>
.chat-home {
  min-height: 100vh;
  padding: 84px 0 32px;
  color: #ecf3fa;
  background:
    radial-gradient(circle at 18% 8%, rgba(213, 174, 106, 0.1), transparent 34%),
    radial-gradient(circle at 84% 18%, rgba(74, 126, 168, 0.14), transparent 38%),
    linear-gradient(180deg, #0d171d 0%, #142430 58%, #0f1a22 100%);
}

.chat-shell {
  width: min(980px, calc(100% - 32px));
  margin: 0 auto;
}

.chat-panel {
  display: flex;
  flex-direction: column;
  min-height: calc(100vh - 140px);
  padding: 18px;
  border: 1px solid rgba(213, 174, 106, 0.2);
  border-radius: 24px;
  background: rgba(10, 20, 28, 0.74);
  box-shadow: 0 28px 80px rgba(0, 0, 0, 0.35);
  backdrop-filter: blur(24px);
}

.chat-topline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.chat-status {
  display: flex;
  align-items: center;
  gap: 8px;
  color: rgba(236, 243, 250, 0.72);
  font-size: 13px;
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #4ade80;
  box-shadow: 0 0 8px rgba(74, 222, 128, 0.6);
}

.clear-btn {
  padding: 6px 10px;
  border: 0;
  border-radius: 8px;
  color: rgba(236, 243, 250, 0.55);
  font-size: 12px;
  background: transparent;
  cursor: pointer;
}

.clear-btn:hover:not(:disabled) {
  color: #e8c98f;
  background: rgba(213, 174, 106, 0.08);
}

.clear-btn:disabled {
  cursor: not-allowed;
  opacity: 0.4;
}

.chat-messages {
  flex: 1;
  min-height: 280px;
  max-height: none;
  overflow-y: auto;
  padding: 8px 6px;
  scroll-behavior: smooth;
}

.chat-welcome {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  min-height: 300px;
  padding: 24px;
  text-align: center;
  color: rgba(236, 243, 250, 0.72);
  line-height: 1.8;
}

.welcome-mark {
  display: inline-flex;
  width: 44px;
  height: 44px;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(213, 174, 106, 0.4);
  border-radius: 50%;
  color: #e8c98f;
  font-size: 18px;
}

.message-row {
  display: flex;
  margin: 12px 0;
}

.message-row.user {
  justify-content: flex-end;
}

.message-row.assistant {
  justify-content: flex-start;
}

.message-bubble {
  max-width: 78%;
  padding: 12px 16px;
  border-radius: 16px;
  font-size: 14px;
  line-height: 1.75;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.message-row.user .message-bubble {
  color: #16222b;
  background: linear-gradient(135deg, #e8c98f, #d5ae6a);
  border-bottom-right-radius: 6px;
}

.message-row.assistant .message-bubble {
  color: #e8f1f8;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-bottom-left-radius: 6px;
}

.typing {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 22px;
}

.typing-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: rgba(232, 201, 143, 0.85);
  animation: typingPulse 1.2s infinite ease-in-out;
}

.typing-dot:nth-child(2) {
  animation-delay: 0.15s;
}

.typing-dot:nth-child(3) {
  animation-delay: 0.3s;
}

@keyframes typingPulse {
  0%, 80%, 100% { opacity: 0.3; transform: translateY(0); }
  40% { opacity: 1; transform: translateY(-2px); }
}

.plan-card {
  margin: 14px 0 6px;
  padding: 16px;
  border: 1px solid rgba(213, 174, 106, 0.28);
  border-radius: 16px;
  background: rgba(213, 174, 106, 0.06);
}

.plan-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.plan-label {
  margin: 0 0 4px;
  color: #d9b56d;
  font-size: 11px;
  letter-spacing: 0.12em;
}

.plan-title {
  margin: 0;
  color: #f4f8fc;
  font-size: 18px;
  font-weight: 600;
}

.plan-open {
  flex: 0 0 auto;
  padding: 8px 14px;
  border: 0;
  border-radius: 10px;
  color: #17232c;
  font-size: 13px;
  font-weight: 700;
  background: linear-gradient(135deg, #e8c98f, #d5ae6a);
  cursor: pointer;
}

.plan-meta {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin: 14px 0 0;
}

.plan-meta div {
  min-width: 0;
}

.plan-meta dt {
  color: rgba(236, 243, 250, 0.5);
  font-size: 11px;
}

.plan-meta dd {
  margin: 3px 0 0;
  color: #e8f1f8;
  font-size: 13px;
  overflow-wrap: anywhere;
}

.plan-line {
  display: flex;
  gap: 10px;
  margin-top: 10px;
  font-size: 12px;
  line-height: 1.7;
}

.plan-line > span {
  flex: 0 0 auto;
  color: rgba(236, 243, 250, 0.5);
}

.plan-line p {
  margin: 0;
  color: #e8f1f8;
  overflow-wrap: anywhere;
}

.plan-alts {
  margin: 0;
  padding-left: 16px;
  color: #e8f1f8;
}

.plan-hint {
  margin: 12px 0 0;
  color: rgba(236, 243, 250, 0.45);
  font-size: 11px;
  line-height: 1.6;
}

.suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  padding: 14px 4px 4px;
}

.suggestion-chip {
  padding: 9px 14px;
  border: 1px solid rgba(213, 174, 106, 0.28);
  border-radius: 999px;
  color: #e8d6b3;
  font-size: 13px;
  background: rgba(213, 174, 106, 0.08);
  cursor: pointer;
  transition: background 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
}

.suggestion-chip:hover:not(:disabled) {
  background: rgba(213, 174, 106, 0.16);
  border-color: rgba(213, 174, 106, 0.5);
  transform: translateY(-1px);
}

.suggestion-chip:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.composer {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  margin-top: 14px;
  padding: 10px;
  border: 1px solid rgba(213, 174, 106, 0.25);
  border-radius: 18px;
  background: rgba(4, 10, 15, 0.6);
}

.composer:focus-within {
  border-color: rgba(213, 174, 106, 0.6);
  box-shadow: 0 0 0 3px rgba(213, 174, 106, 0.1);
}

.composer-input {
  flex: 1;
  min-height: 42px;
  max-height: 140px;
  padding: 10px 8px;
  border: 0;
  outline: 0;
  resize: vertical;
  color: #f4f8fc;
  font: inherit;
  font-size: 14px;
  line-height: 1.6;
  background: transparent;
}

.composer-input::placeholder {
  color: rgba(236, 243, 250, 0.38);
}

.composer-send {
  flex: 0 0 auto;
  min-width: 78px;
  min-height: 42px;
  padding: 0 18px;
  border: 0;
  border-radius: 12px;
  color: #17232c;
  font-size: 14px;
  font-weight: 700;
  background: linear-gradient(135deg, #e8c98f, #d5ae6a);
  cursor: pointer;
  transition: filter 0.2s ease, opacity 0.2s ease;
}

.composer-send:hover:not(:disabled) {
  filter: brightness(1.05);
}

.composer-send:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.chat-hint {
  margin: 10px 4px 0;
  color: rgba(236, 243, 250, 0.4);
  font-size: 11px;
  line-height: 1.6;
  text-align: center;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 640px) {
  .chat-home {
    padding: 78px 0 16px;
  }

  .chat-shell {
    width: min(100% - 20px, 980px);
  }

  .chat-panel {
    min-height: calc(100vh - 100px);
    padding: 14px;
    border-radius: 18px;
  }

  .message-bubble {
    max-width: 88%;
  }

  .plan-meta {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .composer-send {
    min-width: 64px;
    padding: 0 12px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .chat-messages {
    scroll-behavior: auto;
  }

  .typing-dot {
    animation: none;
  }

  .suggestion-chip {
    transition: none;
  }
}
</style>
