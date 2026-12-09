<script setup lang="ts">
defineProps<{
  source: string;
  fetchedAt?: string;
  loading: boolean;
}>();
const emit = defineEmits<{ reload: [] }>();
</script>

<template>
  <div class="integration-head">
    <p class="muted">
      Sumber: API live {{ source }}. Kredensial mitra dibaca server, tidak dikirim ke browser.
      <span v-if="fetchedAt"> · Diambil {{ new Date(fetchedAt).toLocaleString("id-ID") }}</span>
    </p>
    <button class="btn ghost" type="button" :disabled="loading" @click="emit('reload')">
      {{ loading ? "Memuat…" : "Muat ulang" }}
    </button>
  </div>
</template>
