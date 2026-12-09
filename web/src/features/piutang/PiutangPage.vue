<script setup lang="ts">
import { computed } from "vue";

import QueryFilters from "../../components/QueryFilters.vue";
import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const BUCKETS = [
  { key: "0-30", label: "0–30 hari", tone: "b1" },
  { key: "31-60", label: "31–60 hari", tone: "b2" },
  { key: "61-90", label: "61–90 hari", tone: "b3" },
  { key: ">90", label: "> 90 hari", tone: "b4" },
] as const;

const receivables = computed(() => dashboard.data?.receivables);
const customers = computed(() =>
  [...(receivables.value?.customers ?? [])].sort((a, b) => b.outstanding_minor - a.outstanding_minor),
);
const { page, pages, total, rows } = usePager(customers);

const bucketTotal = computed(() =>
  BUCKETS.reduce((sum, bucket) => sum + (receivables.value?.buckets_minor[bucket.key] ?? 0), 0),
);
const aged = computed(() =>
  BUCKETS.slice(1).reduce((sum, bucket) => sum + (receivables.value?.buckets_minor[bucket.key] ?? 0), 0),
);
const share = (key: string) =>
  bucketTotal.value === 0 ? 0 : ((receivables.value?.buckets_minor[key] ?? 0) / bucketTotal.value) * 100;
const cell = (value: number | undefined) => (value ? format(value) : "–");
</script>

<template>
  <QueryFilters :fields="[{ key: 'as_of', label: 'Per tanggal', type: 'date' }]" />

  <template v-if="dashboard.data && receivables">
    <section class="stats" aria-label="Ringkasan piutang">
      <div class="stat">
        <span>Total piutang</span>
        <b>Rp {{ format(bucketTotal) }}</b>
      </div>
      <div class="stat">
        <span>Berumur lebih dari 30 hari</span>
        <b :class="{ 'text-danger': aged > 0 }">Rp {{ format(aged) }}</b>
      </div>
      <div class="stat">
        <span>Pelanggan dengan saldo</span>
        <b>{{ total }}</b>
      </div>
      <div class="stat">
        <span>Dihitung per</span>
        <b>{{ receivables.as_of }}</b>
      </div>
    </section>

    <section class="panel" aria-labelledby="piutang-title">
      <header class="panel-head">
        <h2 id="piutang-title">Umur piutang</h2>
        <span class="count">dari tanggal jatuh tempo</span>
      </header>
      <div v-if="bucketTotal > 0" class="aging-bar" role="img" :aria-label="`Komposisi umur piutang, total Rp ${format(bucketTotal)}`">
        <span
          v-for="bucket in BUCKETS"
          :key="bucket.key"
          :class="bucket.tone"
          :style="{ width: `${share(bucket.key)}%` }"
        ></span>
      </div>
      <ul class="aging-legend">
        <li v-for="bucket in BUCKETS" :key="bucket.key">
          <span class="swatch" :class="bucket.tone" aria-hidden="true"></span>
          <span>{{ bucket.label }}</span>
          <b>Rp {{ format(receivables.buckets_minor[bucket.key] ?? 0) }}</b>
        </li>
      </ul>
    </section>

    <section class="panel" aria-labelledby="pelanggan-title">
      <header class="panel-head">
        <h2 id="pelanggan-title">Piutang per pelanggan</h2>
        <span class="count">{{ total }} pelanggan, saldo terbesar di atas</span>
      </header>
      <p v-if="total === 0" class="panel-empty">
        Belum ada piutang per tanggal ini. Pilih tanggal lain, atau terbitkan invoice dari CRM.
      </p>
      <template v-else>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Pelanggan</th>
                <th v-for="bucket in BUCKETS" :key="bucket.key" scope="col" class="num">{{ bucket.label }}</th>
                <th scope="col" class="num">Total</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="customer in rows" :key="customer.customer_id">
                <td class="nowrap strong">{{ customer.customer_id }}</td>
                <td
                  v-for="bucket in BUCKETS"
                  :key="bucket.key"
                  class="num"
                  :class="{
                    muted: !customer.buckets_minor[bucket.key],
                    'text-danger': bucket.key === '>90' && customer.buckets_minor[bucket.key],
                  }"
                >
                  {{ cell(customer.buckets_minor[bucket.key]) }}
                </td>
                <td class="num strong">{{ format(customer.outstanding_minor) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <TablePager :page="page" :pages="pages" :total="total" @update:page="page = $event" />
      </template>
    </section>
  </template>
</template>
