<script setup lang="ts">
import { computed, toRef } from "vue";

import { format } from "../format";
import type { Column, IntegrationRow, IntegrationSection } from "../types";
import { usePager } from "../usePager";
import TablePager from "./TablePager.vue";

const props = defineProps<{
  title: string;
  origin: "live" | "cermin";
  section?: IntegrationSection;
  columns: Column[];
  loading?: boolean;
}>();

const items = computed<IntegrationRow[]>(() =>
  props.section?.ok ? (props.section.items ?? []) : [],
);
const { page, pages, total, rows } = usePager(items);

function cell(row: IntegrationRow, column: Column): string {
  const value = row[column.key];
  if (value === null || value === undefined) return "-";
  if (column.money) return `Rp ${format(Number(value))}`;
  return String(value);
}
</script>

<template>
  <section class="panel">
    <header class="panel-head">
      <h2>{{ title }}</h2>
      <span class="count">
        <span class="origin" :class="origin">{{ origin === "live" ? "API live" : "cermin Keuangan" }}</span>
        <template v-if="section?.ok"> · {{ section.count ?? 0 }} baris</template>
      </span>
    </header>

    <p v-if="loading && !section" class="panel-empty">Memuat {{ title }}…</p>
    <p v-else-if="section && !section.ok" class="panel-error" role="status">
      {{ section.error?.message ?? "Sumber tidak dapat dibaca" }}
      <span v-if="section.error?.status" class="rid">HTTP {{ section.error.status }}</span>
    </p>
    <p v-else-if="total === 0" class="panel-empty">Tidak ada data.</p>

    <template v-else>
      <div class="table-wrap">
        <table class="table-secondary">
          <thead>
            <tr>
              <th
                v-for="column in columns"
                :key="column.key"
                scope="col"
                :class="{ num: column.numeric || column.money }"
              >
                {{ column.label }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in rows" :key="String(row.id ?? row[columns[0].key] ?? index)">
              <td
                v-for="column in columns"
                :key="column.key"
                :class="{ num: column.numeric || column.money, nowrap: column.nowrap }"
              >
                {{ cell(row, column) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <TablePager
        :page="page"
        :pages="pages"
        :total="total"
        @update:page="page = $event"
      />
    </template>
  </section>
</template>
