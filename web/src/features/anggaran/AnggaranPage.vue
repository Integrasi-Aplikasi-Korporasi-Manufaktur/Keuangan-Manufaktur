<script setup lang="ts">
import { computed } from "vue";

import QueryFilters from "../../components/QueryFilters.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const budgets = computed(() =>
  Object.entries(dashboard.data?.budgets ?? {})
    .map(([costCenter, remaining]) => ({ costCenter, remaining }))
    .sort((a, b) => b.remaining - a.remaining),
);
const budgetPager = usePager(budgets);
const largest = computed(() => Math.max(1, ...budgets.value.map((row) => row.remaining)));

const accruals = computed(() => dashboard.data?.payroll.accruals);
const payrollPager = usePager(accruals);
</script>

<template>
  <QueryFilters :fields="[{ key: 'period', label: 'Periode', placeholder: 'YYYY-MM' }]" />

  <template v-if="dashboard.data">
    <section class="stats" aria-label="Ringkasan anggaran dan payroll">
      <div class="stat">
        <span>Anggaran tersisa</span>
        <b>Rp {{ format(dashboard.data.summary.budget_remaining_minor) }}</b>
      </div>
      <div class="stat">
        <span>Cost center</span>
        <b>{{ budgetPager.total.value }}</b>
      </div>
      <div class="stat">
        <span>Payroll belum dibayar</span>
        <b>Rp {{ format(dashboard.data.payroll.outstanding_minor) }}</b>
      </div>
      <div class="stat">
        <span>Run payroll</span>
        <b>{{ payrollPager.total.value }}</b>
      </div>
    </section>

    <section class="panel" aria-labelledby="anggaran-title">
      <header class="panel-head">
        <div>
          <h2 id="anggaran-title">Anggaran per cost center</h2>
          <p class="panel-sub">Sisa setelah reservasi gaji dari HRM dan reservasi bahan dari SCM.</p>
        </div>
        <span class="count">{{ budgetPager.total.value }} cost center</span>
      </header>
      <p v-if="budgetPager.total.value === 0" class="panel-empty">Belum ada anggaran pada periode ini.</p>
      <template v-else>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Cost center</th>
                <th scope="col" class="bar-col">Proporsi</th>
                <th scope="col" class="num">Sisa anggaran</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in budgetPager.rows.value" :key="row.costCenter">
                <td class="nowrap strong">{{ row.costCenter }}</td>
                <td class="bar-col">
                  <span class="meter" aria-hidden="true"><span :style="{ width: `${(row.remaining / largest) * 100}%` }"></span></span>
                </td>
                <td class="num strong">{{ format(row.remaining) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <TablePager
          :page="budgetPager.page.value"
          :pages="budgetPager.pages.value"
          :total="budgetPager.total.value"
          @update:page="budgetPager.page.value = $event"
        />
      </template>
    </section>

    <section class="panel" aria-labelledby="payroll-title">
      <header class="panel-head">
        <div>
          <h2 id="payroll-title">Payroll</h2>
          <p class="panel-sub">Payroll accrual dari HRM. Total adalah gaji bersih; PPh 21 dan BPJS dicatat sebagai utang terpisah.</p>
        </div>
        <span class="count">{{ payrollPager.total.value }} run</span>
      </header>
      <p v-if="payrollPager.total.value === 0" class="panel-empty">Belum ada payroll pada periode ini.</p>
      <template v-else>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Periode</th>
                <th scope="col" class="num">Gaji bersih</th>
                <th scope="col" class="num">Dibayar</th>
                <th scope="col" class="num">Sisa</th>
                <th scope="col">Jurnal</th>
                <th scope="col">Pembayaran</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in payrollPager.rows.value" :key="row.run_id">
                <td class="nowrap strong">{{ row.run_id }}</td>
                <td class="nowrap muted">{{ row.period }}</td>
                <td class="num">{{ format(row.total_minor) }}</td>
                <td class="num muted">{{ format(row.paid_minor) }}</td>
                <td class="num strong">{{ format(row.total_minor - row.paid_minor) }}</td>
                <td><StatusBadge :code="row.status" /></td>
                <td><StatusBadge :code="row.payment_status" /></td>
              </tr>
            </tbody>
          </table>
        </div>
        <TablePager
          :page="payrollPager.page.value"
          :pages="payrollPager.pages.value"
          :total="payrollPager.total.value"
          @update:page="payrollPager.page.value = $event"
        />
      </template>
    </section>
  </template>
</template>
