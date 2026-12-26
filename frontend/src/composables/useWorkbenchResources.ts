import { computed, inject, provide, ref, shallowRef, watch, type InjectionKey, type Ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { useDialog, useMessage } from 'naive-ui'
import { getGovernanceState, updateGovernanceContract } from '@/api/governance'
import { foreshadowApi } from '@/api/foreshadow'
import { narrativeEngineApi } from '@/api/narrativeEngine'
import { useWorkbenchRefreshStore } from '@/stores/workbenchRefreshStore'
import { contractFields, contractPayload, type ContractDraft } from '@/domain/narrativeContract'

/** 一个工作台实例内共用一次读取。刷新可替换旧请求，迟到的响应不回写。 */
function bookResource<T>(slug: Ref<string>, fetch: (id: string) => Promise<T>) {
  const data = shallowRef<T | null>(null)
  const loading = ref(false)
  const failed = ref(false)
  let pending: Promise<void> | undefined

  function reload() {
    if (!slug.value) return Promise.resolve()
    loading.value = true
    failed.value = false
    const task = fetch(slug.value).then(result => {
      if (pending === task) data.value = result
    }).catch(() => {
      if (pending === task) failed.value = true
    }).finally(() => {
      if (pending !== task) return
      pending = undefined
      loading.value = false
    })
    pending = task
    return task
  }

  function ensure() {
    return pending ?? (data.value === null ? reload() : Promise.resolve())
  }

  watch(slug, () => {
    pending = undefined
    data.value = null
    loading.value = failed.value = false
  }, { flush: 'sync' })
  return { data, loading, failed, ensure, reload }
}

function createResources(slug: Ref<string>) {
  const signals = useWorkbenchRefreshStore()
  const dialog = useDialog()
  const message = useMessage()
  const ledger = bookResource(slug, id => foreshadowApi.list(id))
  const evolution = bookResource(slug, id => narrativeEngineApi.getStoryEvolution(id))
  const governance = bookResource(slug, getGovernanceState)
  const pendingEntries = computed(() => ledger.data.value?.filter(entry => entry.status === 'pending') ?? [])
  const pendingCount = computed(() => ledger.failed.value || !ledger.data.value ? null : pendingEntries.value.length)

  watch(slug, () => { void ledger.ensure() }, { immediate: true })
  watch(() => signals.foreshadowTick, () => { void ledger.reload() })
  watch(() => [signals.deskTick, signals.chroniclesTick], () => {
    if (evolution.data.value || evolution.loading.value) void evolution.reload()
    if (governance.data.value || governance.loading.value) void governance.reload()
  })

  // 仅在输入与最新服务器快照不同时保留副本，切换标签和后台刷新不会改写它。
  const draft = ref<ContractDraft | null>(null)
  const saving = ref(false)
  const baseline = computed(() => governance.data.value && contractFields(governance.data.value.contract))
  const fields = computed(() => draft.value ?? baseline.value)
  const dirty = computed(() => draft.value !== null)
  function change(key: keyof ContractDraft, value: string) {
    if (!fields.value || !baseline.value || saving.value) return
    const next = { ...fields.value, [key]: value }
    draft.value = (Object.keys(next) as (keyof ContractDraft)[]).every(k => next[k] === baseline.value?.[k]) ? null : next
  }
  function discard() { draft.value = null }
  watch(slug, discard, { flush: 'sync' })

  async function save() {
    const state = governance.data.value
    if (saving.value || !draft.value || !state) return false
    saving.value = true
    try {
      const contract = await updateGovernanceContract(slug.value, contractPayload(draft.value, state.contract))
      governance.data.value = { ...governance.data.value!, contract }
      discard()
      message.success('叙事契约已保存')
      await governance.reload()
      return true
    } catch {
      message.error('保存失败，已保留本次修改，请重试')
      return false
    } finally {
      saving.value = false
    }
  }

  async function confirmChanges(refresh = false) {
    if (saving.value) {
      message.info('正在保存契约，请稍候')
      return false
    }
    if (!dirty.value) {
      if (refresh) await governance.reload()
      return true
    }
    return new Promise<boolean>(resolve => {
      dialog.warning({
        title: '叙事契约尚未保存',
        content: '保存后继续，或放弃这次修改。关闭窗口可继续编辑。',
        positiveText: '保存并继续',
        negativeText: '放弃修改',
        maskClosable: false,
        onPositiveClick: async () => { resolve(await save()) },
        onNegativeClick: async () => { discard(); if (refresh) await governance.reload(); resolve(true) },
        onClose: () => { resolve(false) },
        onEsc: () => { resolve(false) },
      })
    })
  }

  onBeforeRouteLeave(() => confirmChanges())
  onBeforeRouteUpdate((to, from) => to.params.slug === from.params.slug || confirmChanges())

  function refreshContract() {
    return confirmChanges(true)
  }

  watch(dirty, (hasChanges, _, cleanup) => {
    if (!hasChanges) return
    function warnBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', warnBeforeUnload)
    cleanup(() => window.removeEventListener('beforeunload', warnBeforeUnload))
  })

  return {
    ledger, pendingEntries, pendingCount, evolution, governance,
    contract: { fields, dirty, saving, save, change, discard, refreshContract },
  }
}

const key: InjectionKey<ReturnType<typeof createResources>> = Symbol('workbenchResources')

export function provideWorkbenchResources(slug: Ref<string>) {
  provide(key, createResources(slug))
}

export function useWorkbenchResources() {
  const resources = inject(key)
  if (!resources) throw new Error('工作台数据未初始化')
  return resources
}
