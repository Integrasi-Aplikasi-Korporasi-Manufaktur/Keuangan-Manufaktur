<script setup lang="ts">
import { computed } from "vue";

import QueryFilters from "../../components/QueryFilters.vue";
import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const BUCKETS = ["0-30", "31-60", "61-90", ">90"] as const;
const customers = computed(() => dashboard.data?.receivables.customers);
const { page, pages, total, rows } = usePager(customers);
</script>

<template>
  <QueryFilters :fields="[{ key: 'as_of', label: 'Per tanggal', type: 'date' }]" />

  <section v-if="dashboard.data" class="panel" aria-labelledby="piutang-title">
    <header class="panel-head">
      <h2 id="piutang-title">Piutang</h2>
      <span class="count">{{ total }} pelanggan</span>
    </header>
    <div class="aging">
      <div v-for="bucket in BUCKETS" :key="bucket" class="aging-item">
        <span>{{ bucket }} hari</span>
        <b>Rp {{ format(dashboard.data.receivables.buckets_minor[bucket] ?? 0) }}</b>
      </div>
    </div>
    <p v-if="total === 0" class="panel-empty">
      Belum ada piutang. Coba periode atau tanggal lain.
    </p>
    <template v-else>
      <div class="table-wrap">
        <table class="table-secondary">
          <thead>
            <tr>
              <th scope="col">Pelanggan</th>
              <th v-for="bucket in BUCKETS" :key="bucket" scope="col" class="num">{{ bucket }}</th>
              <th scope="col" class="num">Total</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="customer in rows" :key="customer.customer_id">
              <td class="nowrap">{{ customer.customer_id }}</td>
              <td v-for="bucket in BUCKETS" :key="bucket" class="num">
                {{ format(customer.buckets_minor[bucket] ?? 0) }}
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
