<script setup lang="ts">
import { computed } from "vue";

import { PAGE_SIZE } from "../usePager";

const props = defineProps<{ page: number; pages: number; total: number; perPage?: number }>();
const size = computed(() => props.perPage ?? PAGE_SIZE);
const emit = defineEmits<{ "update:page": [value: number] }>();

const from = computed(() => (props.total === 0 ? 0 : (props.page - 1) * size.value + 1));
const to = computed(() => Math.min(props.page * size.value, props.total));
</script>

<template>
  <!-- Pager hanya muncul bila data lebih dari satu halaman. -->
  <div v-if="pages > 1" class="pager">
    <span class="pager-info">Menampilkan {{ from }}–{{ to }} dari {{ total }}</span>
    <div class="pager-actions">
      <button
        class="btn ghost"
        type="button"
        :disabled="page <= 1"
        @click="emit('update:page', page - 1)"
      >
        Sebelumnya
      </button>
      <span class="pager-info">Halaman {{ page }} / {{ pages }}</span>
      <button
        class="btn ghost"
        type="button"
        :disabled="page >= pages"
        @click="emit('update:page', page + 1)"
      >
        Berikutnya
      </button>
    </div>
  </div>
</template>
