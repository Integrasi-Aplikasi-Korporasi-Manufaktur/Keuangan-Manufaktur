<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";

import StatusBadge from "../../components/StatusBadge.vue";
import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { paymentType } from "../../status";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const bills = computed(() => dashboard.data?.payables.bills);
const billPager = usePager(bills);

const pending = computed(() => dashboard.data?.payments.pending);
const paymentPager = usePager(pending);
</script>

<template>
  <template v-if="dashboard.data">
    <section class="stats" aria-label="Ringkasan utang">
      <div class="stat">
        <span>Utang vendor belum lunas</span>
        <b>Rp {{ format(dashboard.data.payables.outstanding_minor) }}</b>
      </div>
      <div class="stat">
        <span>Tagihan terbuka</span>
        <b>{{ billPager.total.value }}</b>
      </div>
      <div class="stat">
        <span>Menunggu persetujuan</span>
        <b>Rp {{ format(dashboard.data.payments.pending_minor) }}</b>
      </div>
      <div class="stat">
        <span>Pembayaran menunggu</span>
        <b>{{ dashboard.data.payments.pending_count }}</b>
      </div>
    </section>

    <section class="panel" aria-labelledby="utang-title">
      <header class="panel-head">
        <div>
          <h2 id="utang-title">Tagihan vendor</h2>
          <p class="panel-sub">Tagihan supplier dari SCM yang lolos three-way match (PO, goods receipt, tagihan).</p>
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
                <th scope="col" class="po-cell">PO</th>
                <th scope="col">Tanggal</th>
                <th scope="col" class="num">Nilai</th>
                <th scope="col" class="num">Dibayar</th>
                <th scope="col" class="num">Sisa</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="bill in billPager.rows.value" :key="bill.bill_no">
                <td class="nowrap strong">{{ bill.bill_no }}</td>
                <td class="nowrap po-cell muted">{{ bill.po_code }}</td>
                <td class="nowrap muted">{{ bill.bill_date }}</td>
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

    <section class="panel" aria-labelledby="pembayaran-title">
      <header class="panel-head">
        <div>
          <h2 id="pembayaran-title">Pembayaran menunggu persetujuan</h2>
          <p class="panel-sub">
            Dibuat oleh maker. Kas baru bergerak setelah checker lain menyetujui di menu
            <RouterLink to="/persetujuan">Persetujuan</RouterLink>.
          </p>
        </div>
        <span class="count">{{ paymentPager.total.value }} pembayaran</span>
      </header>
      <p v-if="paymentPager.total.value === 0" class="panel-empty">
        Tidak ada pembayaran menunggu persetujuan.
      </p>
      <template v-else>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">ID</th>
                <th scope="col">Jenis</th>
                <th scope="col">Referensi</th>
                <th scope="col">Tanggal bayar</th>
                <th scope="col" class="num">Nominal</th>
                <th scope="col">Maker</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="payment in paymentPager.rows.value" :key="payment.payment_id">
                <td class="nowrap muted">#{{ payment.payment_id }}</td>
                <td class="nowrap">{{ paymentType(payment.reference_type) }}</td>
                <td class="nowrap strong">{{ payment.reference_id }}</td>
                <td class="nowrap muted">{{ payment.paid_on }}</td>
                <td class="num strong">{{ format(payment.amount_minor) }}</td>
                <td class="nowrap">{{ payment.maker }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <TablePager
          :page="paymentPager.page.value"
          :pages="paymentPager.pages.value"
          :total="paymentPager.total.value"
          @update:page="paymentPager.page.value = $event"
        />
      </template>
    </section>
  </template>
</template>
