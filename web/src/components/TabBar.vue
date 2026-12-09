<script setup lang="ts">
import { RouterLink } from "vue-router";

defineProps<{
  label: string;
  tabs: { to: string | { path: string; query?: Record<string, string> }; label: string; active: boolean; count?: number }[];
}>();
</script>

<template>
  <nav class="tabs" :aria-label="label">
    <RouterLink
      v-for="tab in tabs"
      :key="tab.label"
      :to="tab.to"
      class="tab"
      :class="{ active: tab.active }"
      :aria-current="tab.active ? 'page' : undefined"
    >
      {{ tab.label }}
      <span v-if="tab.count !== undefined" class="tab-count">{{ tab.count }}</span>
    </RouterLink>
  </nav>
</template>
