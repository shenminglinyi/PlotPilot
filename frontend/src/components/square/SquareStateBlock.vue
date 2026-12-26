<template>
  <!-- 云端读取失败/需登录的统一占位块 -->
  <div class="square-state" :class="{ 'needs-login': needsLogin, 'is-suspended': suspended }">
    <span class="state-icon" aria-hidden="true">
      <PpMoon v-if="suspended" />
      <PpPadlock v-else-if="needsLogin" />
      <PpCircleAlert v-else />
    </span>
    <p class="state-title">{{ title }}</p>
    <p v-if="hint" class="state-hint">{{ hint }}</p>
    <div class="state-actions">
      <button v-if="suspended" type="button" class="state-btn ghost" @click="$emit('retry')">稍后再试</button>
      <template v-else>
        <button v-if="needsLogin" type="button" class="state-btn primary" @click="$emit('login')">登录云端</button>
        <button type="button" class="state-btn" @click="$emit('retry')">重试</button>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { CircleAlert as PpCircleAlert, Moon as PpMoon, Padlock as PpPadlock } from '@/components/icons'
import { computed } from 'vue'
import { CloudSquareError } from '@/api/cloudSquare'

const props = defineProps<{
  error: CloudSquareError | null
  showLogin?: boolean
}>()

defineEmits<{
  (e: 'retry'): void
  (e: 'login'): void
}>()

/** 管理端斩断：整页只留一句「线上暂未提供服务，静待～」+ 轻刷新 */
const suspended = computed(() => props.error?.kind === 'suspended')

const needsLogin = computed(() => props.error?.kind === 'auth' && props.showLogin !== false)

const title = computed(() => {
  if (suspended.value) return props.error?.message || '线上暂未提供服务，静待～'
  if (props.error?.kind === 'auth') return needsLogin.value ? '登录后查看' : '需要登录云端'
  if (props.error?.kind === 'unreachable') return '云端暂不可达'
  if (props.error?.kind === 'upstream') return props.error.message || '云端暂无数据'
  return '加载失败'
})

const hint = computed(() => {
  if (suspended.value) return ''
  if (props.error?.kind === 'auth') {
    return '这部分内容需要登录 plotpilot.xyz 账号；凭证只存本地内核，浏览器零凭证。'
  }
  if (props.error?.kind === 'unreachable') {
    return '检查网络连接，或稍后重试。'
  }
  return props.error?.message || ''
})
</script>

<style scoped>
.square-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 56px 24px;
  text-align: center;
}

.square-state.is-suspended {
  padding: 110px 24px 90px;
}

.square-state.is-suspended .state-icon {
  color: var(--color-gold, #f59e0b);
  opacity: 0.55;
}

.square-state.is-suspended .state-title {
  font-size: var(--font-size-title);
  font-weight: var(--font-weight-strong);
  letter-spacing: var(--tracking-label);
}

.state-btn.ghost {
  background: transparent;
}

.state-icon {
  width: 40px;
  height: 40px;
  color: var(--app-text-muted);
  opacity: 0.6;
}

.state-icon svg {
  width: 40px;
  height: 40px;
}

.state-title {
  margin: 0;
  font-size: var(--font-size-section);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
}

.state-hint {
  margin: 0;
  max-width: 360px;
  font-size: var(--font-size-label);
  line-height: var(--line-height-body);
  color: var(--app-text-muted);
}

.state-actions {
  display: flex;
  gap: 10px;
  margin-top: 8px;
}

.state-btn {
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  color: var(--app-text-secondary);
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  border-radius: 9px;
  padding: 8px 20px;
  cursor: pointer;
  transition: all 0.16s ease;
}

.state-btn:hover {
  border-color: var(--color-brand, #4f46e5);
  color: var(--color-brand, #4f46e5);
}

.state-btn.primary {
  background: var(--color-brand, #4f46e5);
  border-color: var(--color-brand, #4f46e5);
  color: #fff;
}

.state-btn.primary:hover {
  filter: brightness(1.08);
}
</style>
