<script setup lang="ts">
import { computed } from "vue";

import { statusOf } from "../status";

const props = defineProps<{ code: string }>();
const status = computed(() => statusOf(props.code));
</script>

<template>
  <span class="badge" :class="status.tone" :title="code">{{ status.label }}</span>
</template>
