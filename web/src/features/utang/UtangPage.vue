<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";

import StatusBadge from "../../components/StatusBadge.vue";
import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

// Menu ini khusus utang vendor (AP). Pencatatan dan antrean pembayaran ada di menu Pembayaran.
const bills = computed(() => dashboard.data?.payables.bills);
const billPager = usePager(bills);

const billedTotal = computed(() => (bills.value ?? []).reduce((sum, bill) => sum + bill.payable_minor, 0));
const aged = computed(
  () => (bills.value ?? []).filter((bill) => bill.age_days > 30 && bill.outstanding_minor > 0).length,
);
</script>

<template>
  <template v-if="dashboard.data">
    <section class="stats" aria-label="Ringkasan utang vendor">
      <div class="stat">
        <span>Utang vendor belum lunas</span>
        <b>Rp {{ format(dashboard.data.payables.outstanding_minor) }}</b>
      </div>
      <div class="stat">
        <span>Tagihan terbuka</span>
        <b>{{ billPager.total.value }}</b>
      </div>
      <div class="stat">
        <span>Nilai tagihan</span>
        <b>Rp {{ format(billedTotal) }}</b>
      </div>
      <div class="stat">
        <span>Umur lebih dari 30 hari</span>
        <b>{{ aged }}</b>
      </div>
    </section>

    <section class="panel" aria-labelledby="utang-title">
      <header class="panel-head">
        <div>
          <h2 id="utang-title">Tagihan vendor</h2>
          <p class="panel-sub">
            Tagihan supplier dari SCM yang lolos three-way match (PO, goods receipt, tagihan).
            Pembayarannya dicatat di menu <RouterLink to="/pembayaran">Pembayaran</RouterLink>.
          </p>
        </div>
        <span class="count">{{ billPager.total.value }} tagihan</span>
      </header>
      <p v-if="billPager.total.value === 0" class="panel-empty">
        Belum ada utang vendor. Tagihan muncul setelah SCM mengirim vendor bill yang cocok dengan PO dan goods receipt.
      </p>
      <template v-else>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Tagihan</th>
                <th scope="col" class="num">Umur</th>
                <th scope="col" class="num">Nilai</th>
                <th scope="col" class="num">Dibayar</th>
                <th scope="col" class="num">Sisa</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="bill in billPager.rows.value" :key="bill.bill_no">
                <td>
                  <span class="strong">{{ bill.bill_no }}</span>
                  <div class="muted small">PO {{ bill.po_code }} · {{ bill.bill_date }}</div>
                </td>
                <td class="num muted">{{ bill.age_days }} hari</td>
                <td class="num">{{ format(bill.payable_minor) }}</td>
                <td class="num muted">{{ format(bill.paid_minor) }}</td>
                <td class="num strong">{{ format(bill.outstanding_minor) }}</td>
                <td><StatusBadge :code="bill.status" /></td>
              </tr>
            </tbody>
          </table>
        </div>
        <TablePager
          :page="billPager.page.value"
          :pages="billPager.pages.value"
          :total="billPager.total.value"
          @update:page="billPager.page.value = $event"
        />
      </template>
    </section>
  </template>
</template>
