<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";

import QueryFilters from "../../components/QueryFilters.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import { format } from "../../format";
import { approvals, dashboard } from "../../store";

const data = computed(() => dashboard.data);
const balanced = computed(() => data.value?.balance_sheet.balanced ?? false);
const imbalance = computed(() => {
  if (!data.value) return 0;
  const sheet = data.value.balance_sheet;
  return Math.abs(sheet.total_assets_minor - sheet.total_liabilities_equity_minor);
});

const budgetRows = computed(() =>
  (data.value?.budget_periods ?? []).filter((row) => row.period === data.value?.period),
);
const budgetRemaining = computed(() =>
  budgetRows.value.reduce((sum, row) => sum + row.remaining_minor, 0),
);

const taxOutstanding = computed(() =>
  (data.value?.payroll.accruals ?? []).reduce(
    (sum, row) =>
      sum +
      (row.pph21_minor - row.paid_pph21_minor) +
      (row.bpjs_minor - row.paid_bpjs_minor),
    0,
  ),
);

const agedReceivables = computed(() => {
  const buckets = data.value?.receivables.buckets_minor ?? {};
  return (buckets["31-60"] ?? 0) + (buckets["61-90"] ?? 0) + (buckets[">90"] ?? 0);
});

const kpis = computed(() => {
  const d = data.value;
  if (!d) return [];
  return [
    { label: "Kas", value: d.summary.cash_minor, note: "Saldo akun Kas di neraca", to: "/jurnal" },
    {
      label: "Piutang",
      value: d.summary.receivables_minor,
      note: `${d.receivables.customers.length} pelanggan · Rp ${format(agedReceivables.value)} berumur > 30 hari`,
      to: "/piutang",
    },
    {
      label: "Utang vendor",
      value: d.summary.payables_minor,
      note: `${d.payables.bills.length} tagihan belum lunas`,
      to: "/utang",
    },
    {
      label: "Anggaran tersisa",
      value: budgetRemaining.value,
      note: `${budgetRows.value.length} cost center · periode ${d.period}`,
      to: "/anggaran",
    },
  ];
});

type Action = { text: string; amount: number | null; to: string; tone: "warning" | "danger" };
const actions = computed<Action[]>(() => {
  const d = data.value;
  if (!d) return [];
  const list: Action[] = [];
  if (!d.balance_sheet.balanced) {
    list.push({ text: "Neraca tidak seimbang, periksa jurnal", amount: imbalance.value, to: "/jurnal", tone: "danger" });
  }
  if (approvals.pending) {
    list.push({
      text: `${approvals.pending} permintaan mitra menunggu persetujuan`,
      amount: null,
      to: "/persetujuan",
      tone: "warning",
    });
  }
  const old = d.receivables.buckets_minor[">90"] ?? 0;
  if (old > 0) list.push({ text: "Piutang berumur lebih dari 90 hari", amount: old, to: "/piutang", tone: "danger" });
  if (d.payments.pending_count > 0) {
    list.push({
      text: `${d.payments.pending_count} pembayaran menunggu persetujuan checker`,
      amount: d.payments.pending_minor,
      to: "/persetujuan",
      tone: "warning",
    });
  }
  if (d.payroll.outstanding_minor > 0) {
    list.push({ text: "Payroll sudah diposting, belum dibayar", amount: d.payroll.outstanding_minor, to: "/anggaran", tone: "warning" });
  }
  if (taxOutstanding.value > 0) {
    list.push({ text: "PPh 21 dan BPJS payroll belum disetor", amount: taxOutstanding.value, to: "/pembayaran", tone: "warning" });
  }
  if (d.payables.outstanding_minor > 0) {
    list.push({ text: "Tagihan vendor belum lunas", amount: d.payables.outstanding_minor, to: "/utang", tone: "warning" });
  }
  return list;
});
</script>

<template>
  <QueryFilters
    :fields="[
      { key: 'period', label: 'Periode laba rugi', placeholder: 'YYYY-MM' },
      { key: 'as_of', label: 'Neraca per tanggal', type: 'date' },
    ]"
  />

  <template v-if="data">
    <section class="kpis" aria-label="Posisi keuangan">
      <RouterLink v-for="kpi in kpis" :key="kpi.label" :to="kpi.to" class="kpi">
        <span class="kpi-label">{{ kpi.label }}</span>
        <span class="kpi-value"><span class="cur">Rp</span>{{ format(kpi.value) }}</span>
        <span class="kpi-note">{{ kpi.note }}</span>
      </RouterLink>
    </section>

    <div class="grid-2">
      <section class="card" aria-labelledby="laba-title">
        <header class="card-head">
          <h2 id="laba-title">Laba bersih</h2>
          <span class="count">Periode {{ data.profit_loss.period }}</span>
        </header>
        <p class="figure"><span class="cur">Rp</span>{{ format(data.profit_loss.profit_minor) }}</p>
        <dl class="pairs">
          <div>
            <dt>Pendapatan</dt>
            <dd>Rp {{ format(data.profit_loss.revenue_minor) }}</dd>
          </div>
          <div>
            <dt>Beban, retur, dan HPP</dt>
            <dd>Rp {{ format(data.profit_loss.revenue_minor - data.profit_loss.profit_minor) }}</dd>
          </div>
        </dl>
        <p v-if="data.profit_loss.revenue_minor === 0" class="hint">
          Belum ada pendapatan pada periode {{ data.profit_loss.period }}. Isi
          <b>Periode laba rugi</b> di atas, misalnya 2026-11, untuk melihat periode lain.
        </p>
      </section>

      <section class="card" aria-labelledby="neraca-title">
        <header class="card-head">
          <h2 id="neraca-title">Neraca</h2>
          <span class="count">Per {{ data.balance_sheet.as_of }}</span>
        </header>
        <dl class="equation">
          <div>
            <dt>Total aset</dt>
            <dd>Rp {{ format(data.balance_sheet.total_assets_minor) }}</dd>
          </div>
          <span class="eq" aria-hidden="true">=</span>
          <div>
            <dt>Liabilitas + ekuitas</dt>
            <dd>Rp {{ format(data.balance_sheet.total_liabilities_equity_minor) }}</dd>
          </div>
        </dl>
        <div class="row-gap">
          <p class="badge balance" :class="balanced ? 'success' : 'danger'">
            <span class="dot" aria-hidden="true"></span>
            {{ balanced ? "Neraca seimbang" : `Selisih Rp ${format(imbalance)}` }}
          </p>
          <span class="muted small">Periode buku</span>
          <StatusBadge :code="data.summary.period_status" />
        </div>
      </section>
    </div>

    <div class="grid-3">
      <section class="card" aria-labelledby="dp-title">
        <header class="card-head">
          <h2 id="dp-title">DP pelanggan</h2>
          <span class="count">{{ data.advances.items.length }} terbuka</span>
        </header>
        <p class="mini-total">Rp {{ format(data.advances.outstanding_minor) }}</p>
        <p v-if="data.advances.items.length === 0" class="empty-inline">Tidak ada DP yang belum terpakai.</p>
        <ul v-else class="mini-list">
          <li v-for="row in data.advances.items.slice(0, 3)" :key="row.sales_order_id">
            <span class="strong">{{ row.sales_order_id }}</span>
            <span class="muted">{{ row.customer_id }}</span>
            <span class="num">{{ format(row.remaining_minor) }}</span>
          </li>
        </ul>
        <p v-if="data.advances.items.length > 3" class="hint">
          {{ data.advances.items.length - 3 }} DP lain ada di halaman piutang.
        </p>
      </section>

      <section class="card" aria-labelledby="nota-title">
        <header class="card-head">
          <h2 id="nota-title">Nota kredit dan debit</h2>
          <span class="count">{{ data.credit_notes.items.length + data.vendor_debit_notes.items.length }} nota</span>
        </header>
        <dl class="pairs">
          <div>
            <dt>Credit note pelanggan</dt>
            <dd>Rp {{ format(data.credit_notes.total_minor) }}</dd>
          </div>
          <div>
            <dt>Debit note vendor</dt>
            <dd>Rp {{ format(data.vendor_debit_notes.total_minor) }}</dd>
          </div>
        </dl>
        <p v-if="data.vendor_debit_notes.items.length === 0" class="empty-inline">Belum ada debit note vendor.</p>
        <ul v-else class="mini-list">
          <li v-for="row in data.vendor_debit_notes.items.slice(0, 2)" :key="row.debit_note_no">
            <span class="strong">{{ row.debit_note_no }}</span>
            <span class="muted">{{ row.complaint_id }}</span>
            <span class="num">{{ format(row.amount_minor) }}</span>
          </li>
        </ul>
      </section>

      <section class="card" aria-labelledby="hpp-title">
        <header class="card-head">
          <h2 id="hpp-title">HPP produksi</h2>
          <span class="count">{{ data.production.orders.length }} order</span>
        </header>
        <dl class="pairs">
          <div>
            <dt>Biaya produksi tercatat</dt>
            <dd>Rp {{ format(data.production.costs_minor) }}</dd>
          </div>
          <div>
            <dt>Konsumsi bahan konsinyasi</dt>
            <dd>Rp {{ format(data.production.consumption_minor) }}</dd>
          </div>
        </dl>
        <p v-if="data.production.orders.length === 0" class="empty-inline">Belum ada biaya produksi tercatat.</p>
        <ul v-else class="mini-list">
          <li v-for="row in data.production.orders.slice(0, 3)" :key="row.order_code">
            <span class="strong">{{ row.order_code }}</span>
            <span class="muted">{{ row.recorded_on }}</span>
            <span class="num">{{ format(row.amount_minor) }}</span>
          </li>
        </ul>
      </section>
    </div>

    <section class="card" aria-labelledby="tindakan-title">
      <header class="card-head">
        <h2 id="tindakan-title">Perlu tindakan</h2>
        <span class="count">{{ actions.length }} hal</span>
      </header>
      <p v-if="actions.length === 0" class="empty-inline">
        Tidak ada yang perlu ditindaklanjuti: neraca seimbang dan tidak ada tagihan terbuka.
      </p>
      <ul v-else class="actions">
        <li v-for="action in actions" :key="action.text">
          <span class="marker" :class="action.tone" aria-hidden="true"></span>
          <span class="action-text">{{ action.text }}</span>
          <span class="num strong">{{ action.amount === null ? "" : `Rp ${format(action.amount)}` }}</span>
          <RouterLink :to="action.to" class="action-link">Buka</RouterLink>
        </li>
      </ul>
    </section>
  </template>
</template>
