<script setup lang="ts">
import { computed } from "vue";

import QueryFilters from "../../components/QueryFilters.vue";
import { format } from "../../format";
import { dashboard } from "../../store";

const data = computed(() => dashboard.data);
const balanced = computed(() => data.value?.balance_sheet.balanced ?? false);
const imbalance = computed(() => {
  if (!data.value) return 0;
  const sheet = data.value.balance_sheet;
  return Math.abs(sheet.total_assets_minor - sheet.total_liabilities_equity_minor);
});
</script>

<template>
  <QueryFilters :fields="[{ key: 'as_of', label: 'Per tanggal', type: 'date' }]" />

  <section v-if="data" class="summary" aria-labelledby="ringkasan-title">
    <div class="summary-main">
      <h2 id="ringkasan-title">Laba bersih</h2>
      <p class="figure"><span class="cur">Rp</span>{{ format(data.profit_loss.profit_minor) }}</p>
      <p class="badge" :class="{ bad: !balanced }">
        <span class="dot" aria-hidden="true"></span>
        {{ balanced ? "Neraca seimbang" : `Selisih Rp ${format(imbalance)}` }}
      </p>
      <p class="basis">
        Periode {{ data.profit_loss.period }} · per {{ data.balance_sheet.as_of }}
      </p>
    </div>

    <dl class="facts">
      <div>
        <dt>Pendapatan</dt>
        <dd>Rp {{ format(data.profit_loss.revenue_minor) }}</dd>
      </div>
      <div>
        <dt>Total aset</dt>
        <dd>Rp {{ format(data.balance_sheet.total_assets_minor) }}</dd>
      </div>
      <div>
        <dt>Liabilitas + ekuitas</dt>
        <dd>Rp {{ format(data.balance_sheet.total_liabilities_equity_minor) }}</dd>
      </div>
    </dl>

    <dl class="metrics">
      <div>
        <dt>Kas</dt>
        <dd>Rp {{ format(data.summary.cash_minor) }}</dd>
      </div>
      <div>
        <dt>Piutang</dt>
        <dd>Rp {{ format(data.summary.receivables_minor) }}</dd>
      </div>
      <div>
        <dt>Utang vendor</dt>
        <dd>Rp {{ format(data.summary.payables_minor) }}</dd>
      </div>
      <div>
        <dt>Anggaran tersisa</dt>
        <dd>Rp {{ format(data.summary.budget_remaining_minor) }}</dd>
      </div>
      <div>
        <dt>Payroll belum dibayar</dt>
        <dd>Rp {{ format(data.payroll.outstanding_minor) }}</dd>
      </div>
      <div>
        <dt>Status periode</dt>
        <dd>
          <span class="badge" :class="{ neutral: data.summary.period_status !== 'OPEN' }">
            {{ data.summary.period_status }}
          </span>
        </dd>
      </div>
    </dl>
  </section>
</template>
