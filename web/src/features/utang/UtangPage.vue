<script setup lang="ts">
import { computed } from "vue";

import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const bills = computed(() => dashboard.data?.payables.bills);
const { page, pages, total, rows } = usePager(bills);
</script>

<template>
  <section v-if="dashboard.data" class="panel" aria-labelledby="utang-title">
    <header class="panel-head">
      <h2 id="utang-title">Utang vendor</h2>
      <span class="count">{{ total }} tagihan</span>
    </header>
    <p v-if="total === 0" class="panel-empty">Belum ada utang vendor.</p>
    <template v-else>
      <div class="table-wrap">
        <table class="table-secondary">
          <thead>
            <tr>
              <th scope="col">Tagihan</th>
              <th scope="col" class="po-cell">PO</th>
              <th scope="col">Tanggal</th>
              <th scope="col" class="num">Sisa</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="bill in rows" :key="bill.bill_no">
              <td class="nowrap">{{ bill.bill_no }}</td>
              <td class="nowrap po-cell">{{ bill.po_code }}</td>
              <td class="nowrap muted">{{ bill.bill_date }}</td>
              <td class="num strong">{{ format(bill.outstanding_minor) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <TablePager :page="page" :pages="pages" :total="total" @update:page="page = $event" />
    </template>
  </section>
</template>
