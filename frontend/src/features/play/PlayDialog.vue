<template>
  <dialog
    ref="element"
    class="play-dialog"
    :aria-label="title"
    @cancel.prevent="dismiss"
    @click.self="dismiss"
  >
    <section>
      <header>
        <slot name="title"><h2>{{ title }}</h2></slot>
        <button aria-label="关闭" :disabled="busy" @click="dismiss"><Close :size="20" /></button>
      </header>
      <slot />
    </section>
  </dialog>
</template>
<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { Close } from '@/components/icons'
const props = defineProps<{ title: string; busy?: boolean }>()
const emit = defineEmits<{ close: [] }>()
const element = ref<HTMLDialogElement>()
function dismiss() {
  if (!props.busy) emit('close')
}
onMounted(() => element.value?.showModal())
onBeforeUnmount(() => element.value?.close())
</script>
