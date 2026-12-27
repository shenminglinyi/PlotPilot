<template>
  <div class="tool-row" :class="{ selected }">
    <button class="select" :aria-current="selected" :title="node.description || node.name" @click="$emit('select')">
      <strong>{{ node.name }}</strong>
      <span>{{ category }}<i />{{ !node.is_builtin ? '自建' : node.has_user_edit ? '已修改' : '内置' }}
        <template v-if="node.version_count > 1"><i />v{{ node.version_count }}</template>
      </span>
    </button>
    <button class="pp-link" :aria-pressed="favorite" :aria-label="(favorite ? '取消收藏 ' : '收藏 ') + node.name"
      :title="favorite ? '取消收藏' : '收藏'" @click="$emit('bookmark')"><Bookmark :size="17" /></button>
  </div>
</template>
<script setup lang="ts">
import { Bookmark } from '@/components/icons'
import type { PromptNode } from '@/api/llmControl'
defineProps<{ node: PromptNode; selected: boolean; favorite: boolean; category: string }>()
defineEmits<{ select: []; bookmark: [] }>()
</script>
<style scoped>
.tool-row { display: flex; align-items: center; border-radius: 10px; padding: 2px 5px 2px 0; margin-bottom: 3px }
.tool-row:hover { background: var(--app-surface-subtle) }
.tool-row.selected { background: var(--pp-selected); box-shadow: inset 3px 0 var(--color-brand) }
.select { border: 0; background: none; color: inherit; text-align: left; font: inherit; padding: 10px 0 10px 14px; flex: 1; min-width: 0; cursor: pointer }
strong { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; line-height: var(--line-height-body); overflow-wrap: anywhere }
.selected strong, button[aria-pressed=true] { color: var(--color-brand) }
button[aria-pressed=true] svg { fill: currentColor }
span { display: flex; align-items: center; gap: 7px; color: var(--app-text-secondary); font-size: var(--font-size-caption); margin-top: 4px }
i { width: 3px; height: 3px; border-radius: 50%; background: var(--app-text-muted) }
</style>
