<script setup lang="ts">
import { computed } from "vue";

import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const pending = computed(() => dashboard.data?.payments.pending);
const { page, pages, total, rows } = usePager(pending);
</script>

<template>
  <section v-if="dashboard.data" class="panel" aria-labelledby="pembayaran-title">
    <header class="panel-head">
      <h2 id="pembayaran-title">Pembayaran menunggu</h2>
      <span class="count">{{ total }} pembayaran</span>
    </header>
    <p v-if="total === 0" class="panel-empty">Tidak ada pembayaran menunggu persetujuan.</p>
    <template v-else>
      <div class="table-wrap">
        <table class="table-secondary">
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Referensi</th>
              <th scope="col">Tanggal</th>
              <th scope="col" class="num">Nominal</th>
              <th scope="col">Maker</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="payment in rows" :key="payment.payment_id">
              <td class="nowrap">#{{ payment.payment_id }}</td>
              <td>
                <span class="ref">
                  <span class="nowrap">{{ payment.reference_type }}</span>
                  <span class="muted">{{ payment.reference_id }}</span>
                </span>
              </td>
              <td class="nowrap muted">{{ payment.paid_on }}</td>
              <td class="num strong">{{ format(payment.amount_minor) }}</td>
              <td>{{ payment.maker }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <TablePager :page="page" :pages="pages" :total="total" @update:page="page = $event" />
    </template>
  </section>
</template>
