<script setup lang="ts">
import { computed } from "vue";

import QueryFilters from "../../components/QueryFilters.vue";
import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const accruals = computed(() => dashboard.data?.payroll.accruals);
const { page, pages, total, rows } = usePager(accruals);
</script>

<template>
  <QueryFilters :fields="[{ key: 'period', label: 'Periode', placeholder: 'YYYY-MM' }]" />

  <section v-if="dashboard.data" class="panel" aria-labelledby="payroll-title">
    <header class="panel-head">
      <h2 id="payroll-title">Payroll</h2>
      <span class="count">{{ total }} run</span>
    </header>
    <p v-if="total === 0" class="panel-empty">Belum ada payroll pada periode ini.</p>
    <template v-else>
      <div class="table-wrap">
        <table class="table-secondary">
          <thead>
            <tr>
              <th scope="col">Run</th>
              <th scope="col">Periode</th>
              <th scope="col" class="num">Total</th>
              <th scope="col" class="num">Dibayar</th>
              <th scope="col">Status</th>
              <th scope="col">Pembayaran</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="row.run_id">
              <td class="nowrap">{{ row.run_id }}</td>
              <td class="nowrap muted">{{ row.period }}</td>
              <td class="num">{{ format(row.total_minor) }}</td>
              <td class="num">{{ format(row.paid_minor) }}</td>
              <td>{{ row.status }}</td>
              <td>{{ row.payment_status }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <TablePager :page="page" :pages="pages" :total="total" @update:page="page = $event" />
    </template>
  </section>
</template>
