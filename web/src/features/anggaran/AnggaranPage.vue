<script setup lang="ts">
import { computed } from "vue";

import QueryFilters from "../../components/QueryFilters.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import { format } from "../../format";
import { dashboard } from "../../store";

const rows = computed(() => dashboard.data?.budget_periods ?? []);
const period = computed(() => dashboard.data?.period ?? "");

const currentRows = computed(() => rows.value.filter((row) => row.period === period.value));
const pagu = computed(() => currentRows.value.reduce((sum, row) => sum + row.total_minor, 0));
const committed = computed(() => currentRows.value.reduce((sum, row) => sum + row.committed_minor, 0));
const remaining = computed(() => currentRows.value.reduce((sum, row) => sum + row.remaining_minor, 0));

const reservations = computed(() => dashboard.data?.budget_reservations ?? []);
const activeReservations = computed(() => reservations.value.filter((row) => row.released_at === null));
const releasedMinor = computed(() =>
  reservations.value
    .filter((row) => row.released_at !== null)
    .reduce((sum, row) => sum + row.amount_minor, 0),
);

const accruals = computed(() => dashboard.data?.payroll.accruals ?? []);
const payrollOutstanding = computed(() =>
  accruals.value.reduce((sum, row) => sum + row.total_minor - row.paid_minor, 0),
);
const taxOutstanding = computed(() =>
  accruals.value.reduce(
    (sum, row) =>
      sum +
      (row.pph21_minor - row.paid_pph21_minor) +
      (row.bpjs_minor - row.paid_bpjs_minor),
    0,
  ),
);

const share = (value: number, total: number) => (total > 0 ? Math.min(100, (value / total) * 100) : 0);
const source = (kind: string) => (kind === "SALARY" ? "Gaji HRM" : kind === "MATERIAL" ? "Bahan SCM" : kind);
</script>

<template>
  <QueryFilters :fields="[{ key: 'period', label: 'Periode', placeholder: 'YYYY-MM' }]" />

  <template v-if="dashboard.data">
    <section class="stats" aria-label="Anggaran periode berjalan">
      <div class="stat">
        <span>Pagu {{ period }}</span>
        <b>Rp {{ format(pagu) }}</b>
      </div>
      <div class="stat">
        <span>Terikat reservasi</span>
        <b>Rp {{ format(committed) }}</b>
      </div>
      <div class="stat">
        <span>Sisa</span>
        <b>Rp {{ format(remaining) }}</b>
      </div>
      <div class="stat">
        <span>Payroll belum dibayar</span>
        <b>Rp {{ format(payrollOutstanding) }}</b>
      </div>
    </section>

    <section class="panel" aria-labelledby="anggaran-title">
      <header class="panel-head">
        <div>
          <h2 id="anggaran-title">Anggaran per cost center dan periode</h2>
          <p class="panel-sub">
            Sisa = pagu − reservasi yang masih aktif. Reservasi yang sudah dirilis tetap tercatat dan tidak mengurangi sisa.
          </p>
        </div>
        <span class="count">{{ rows.length }} baris</span>
      </header>
      <p v-if="rows.length === 0" class="panel-empty">Belum ada anggaran pada periode ini.</p>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Cost center</th>
              <th scope="col" class="num">Pagu</th>
              <th scope="col" class="num">Terikat</th>
              <th scope="col" class="num">Sisa</th>
              <th scope="col" class="track-col">Pemakaian pagu</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="`${row.cost_center}-${row.period}`">
              <td class="nowrap">
                <span class="strong">{{ row.cost_center }}</span>
                <span class="sub">Periode {{ row.period }}</span>
              </td>
              <td class="num">{{ format(row.total_minor) }}</td>
              <td class="num">{{ row.committed_minor === 0 ? "–" : format(row.committed_minor) }}</td>
              <td class="num strong">{{ format(row.remaining_minor) }}</td>
              <td class="track-col">
                <span
                  class="track"
                  :aria-label="`Terikat Rp ${format(row.committed_minor)} dari pagu Rp ${format(row.total_minor)}`"
                >
                  <span :style="{ width: `${share(row.committed_minor, row.total_minor)}%` }"></span>
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel" aria-labelledby="reservasi-title">
      <header class="panel-head">
        <div>
          <h2 id="reservasi-title">Reservasi anggaran</h2>
          <p class="panel-sub">
            Permintaan gaji dari HRM dan bahan dari SCM yang mengikat pagu. Yang dirilis saat tiga arah cocok atau konsumsi diakui: Rp {{ format(releasedMinor) }}.
          </p>
        </div>
        <span class="count">{{ activeReservations.length }} aktif · {{ reservations.length - activeReservations.length }} rilis</span>
      </header>
      <p v-if="reservations.length === 0" class="panel-empty">Belum ada reservasi pada periode ini.</p>
      <template v-else>
        <div v-if="activeReservations.length === 0" class="panel-empty">
          Semua reservasi sudah dirilis. Sisa anggaran kembali penuh sampai ada permintaan baru.
        </div>
        <div v-else class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Referensi</th>
                <th scope="col">Sumber</th>
                <th scope="col">Periode</th>
                <th scope="col" class="num">Nominal</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in activeReservations" :key="`${row.kind}-${row.external_ref}`">
                <td class="nowrap strong">{{ row.external_ref }}</td>
                <td class="muted">{{ source(row.kind) }} · {{ row.cost_center }}</td>
                <td class="nowrap muted">{{ row.period }}</td>
                <td class="num strong">{{ format(row.amount_minor) }}</td>
                <td><StatusBadge :code="row.status" /></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>

    <section class="panel" aria-labelledby="payroll-title">
      <header class="panel-head">
        <div>
          <h2 id="payroll-title">Payroll</h2>
          <p class="panel-sub">
            Payroll accrual dari HRM. PPh 21 dan BPJS menjadi utang sampai disetor: Rp {{ format(taxOutstanding) }} belum disetor.
          </p>
        </div>
        <span class="count">{{ accruals.length }} run</span>
      </header>
      <p v-if="accruals.length === 0" class="panel-empty">Belum ada payroll pada periode ini.</p>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Run</th>
              <th scope="col" class="num">Gross</th>
              <th scope="col" class="num">PPh 21 + BPJS</th>
              <th scope="col" class="num">Gaji bersih</th>
              <th scope="col" class="num">Dibayar</th>
              <th scope="col" class="num">Sisa</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in accruals" :key="row.run_id">
              <td class="nowrap">
                <span class="strong">{{ row.run_id }}</span>
                <span class="sub">Periode {{ row.period }} · <StatusBadge :code="row.status" /></span>
              </td>
              <td class="num">{{ format(row.gross_minor) }}</td>
              <td class="num">
                {{ format(row.pph21_minor + row.bpjs_minor) }}
                <span class="sub">Belum disetor Rp {{ format(row.pph21_minor + row.bpjs_minor - row.paid_pph21_minor - row.paid_bpjs_minor) }}</span>
              </td>
              <td class="num">{{ format(row.total_minor) }}</td>
              <td class="num muted">{{ format(row.paid_minor) }}</td>
              <td class="num strong">{{ format(row.total_minor - row.paid_minor) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>
