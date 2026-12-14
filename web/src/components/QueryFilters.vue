<script setup lang="ts">
import { reactive, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

export type QueryField = {
  key: string;
  label: string;
  type?: "text" | "date" | "month";
  placeholder?: string;
};

const props = defineProps<{ fields: QueryField[] }>();
const route = useRoute();
const router = useRouter();
const values = reactive<Record<string, string>>({});

function sync() {
  for (const field of props.fields) {
    values[field.key] = String(route.query[field.key] ?? "");
  }
}
sync();
watch(() => route.query, sync);

function apply() {
  const query: Record<string, string> = {};
  for (const [key, value] of Object.entries(route.query)) {
    if (typeof value === "string" && !props.fields.some((field) => field.key === key)) query[key] = value;
  }
  for (const field of props.fields) {
    if (values[field.key]) query[field.key] = values[field.key];
  }
  void router.push({ path: route.path, query });
}

function reset() {
  for (const field of props.fields) values[field.key] = "";
  apply();
}
</script>

<template>
  <form class="toolbar" novalidate @submit.prevent="apply">
    <label v-for="field in fields" :key="field.key">
      {{ field.label }}
      <input
        v-model="values[field.key]"
        :type="field.type ?? 'text'"
        :placeholder="field.placeholder ?? ''"
      />
    </label>
    <button class="btn" type="submit">Terapkan</button>
    <button
      v-if="fields.some((field) => route.query[field.key])"
      class="btn ghost"
      type="button"
      @click="reset"
    >
      Reset
    </button>
  </form>
</template>
