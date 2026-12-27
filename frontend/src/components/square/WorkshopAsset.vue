<template>
  <section v-if="source || variables.length" class="save">
    <p>{{ source ? '保存公开模板为独立副本，可在本机试填、编辑。' : '作者只公开了变量。可用这些字段新建自己的模板，正文需要自己编写。' }}</p>
    <SaveToolButton :draft="draft" :saved-key="savedKey" @saved="savedKey = $event"
      :label="source ? '另存到我的工具' : '按变量新建框架'" />
  </section>
  <p v-else class="detail-summary">此资源没有公开模板或变量，仅供阅读。</p>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import type { SquareAsset } from '@/api/cloudSquare'
import SaveToolButton from './SaveToolButton.vue'

const props = defineProps<{ asset: SquareAsset; author?: string }>()
const savedKey = ref<string>()
const source = computed(() => props.asset.template_text?.trim())
const variables = computed(() => (props.asset.variables ?? []).filter(field => field.key).map(field => ({
  name: field.key, desc: field.label || '', type: 'string', required: field.required,
})))
const draft = computed(() => ({
  name: props.asset.title + (source.value ? ' · 副本' : ' · 变量框架'),
  description: [props.author, props.asset.summary].filter(Boolean).join(' · '),
  variables: variables.value, category: 'creative', tags: props.asset.genre_tags ?? [],
  user_template: source.value || variables.value.map(field => (field.desc || field.name) + ' {' + field.name + '}').join('\n'),
}))
</script>
<style scoped>
.save { background: var(--pp-selected); padding: 16px; border-radius: 10px }
.save p { margin: 0 0 12px }
</style>
