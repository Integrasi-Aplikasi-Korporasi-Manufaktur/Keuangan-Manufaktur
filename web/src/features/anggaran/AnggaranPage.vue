<script setup lang="ts">
import { computed } from "vue";

import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const budgets = computed(() =>
  Object.entries(dashboard.data?.budgets ?? {}).map(([costCenter, remaining]) => ({
    costCenter,
    remaining,
  })),
);
const { page, pages, total, rows } = usePager(budgets);
</script>

<template>
  <section v-if="dashboard.data" class="panel" aria-labelledby="anggaran-title">
    <header class="panel-head">
      <h2 id="anggaran-title">Anggaran</h2>
      <span class="count">{{ total }} cost center</span>
    </header>
    <p v-if="total === 0" class="panel-empty">Belum ada anggaran.</p>
    <template v-else>
      <div class="table-wrap">
        <table class="table-secondary">
          <thead>
            <tr>
              <th scope="col">Cost center</th>
              <th scope="col" class="num">Sisa anggaran</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="row.costCenter">
              <td class="nowrap">{{ row.costCenter }}</td>
              <td class="num strong">{{ format(row.remaining) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <TablePager :page="page" :pages="pages" :total="total" @update:page="page = $event" />
    </template>
  </section>
</template>
