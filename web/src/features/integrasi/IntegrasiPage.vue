<script setup lang="ts">
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";

import SectionTable from "../../components/SectionTable.vue";
import { useIntegrations } from "../../integration";
import type { Column, IntegrationKind } from "../../types";

type SectionSpec = { key: string; title: string; origin: "live" | "cermin"; columns: Column[] };
type Partner = {
  kind: IntegrationKind;
  name: string;
  group: string;
  envVar: string;
  inbound: string[];
  outbound: string[];
  sections: SectionSpec[];
};

const PARTNERS: Partner[] = [
  {
    kind: "crm",
    name: "CRM",
    group: "Kelompok 7",
    envVar: "CRM_BASE_URL",
    inbound: ["Sales order SHIPPED → permintaan invoice", "DP pelanggan dan refund DP", "Komplain kualitas → credit note", "Cek limit kredit dan diskon"],
    outbound: ["Status pembayaran invoice", "Sales order COMPLETED saat lunas", "Aging piutang", "Keputusan persetujuan"],
    sections: [
      {
        key: "customers",
        title: "Pelanggan",
        origin: "live",
        columns: [
          { key: "code", label: "Kode", nowrap: true },
          { key: "name", label: "Nama" },
          { key: "customer_type", label: "Tipe", nowrap: true },
          { key: "credit_limit_minor", label: "Limit kredit", money: true },
          { key: "is_active", label: "Aktif", nowrap: true },
        ],
      },
      {
        key: "sales_orders",
        title: "Sales order",
        origin: "live",
        columns: [
          { key: "order_number", label: "Order", nowrap: true },
          { key: "customer_name", label: "Pelanggan" },
          { key: "status", label: "Status", nowrap: true },
          { key: "total_amount", label: "Total", money: true },
          { key: "payment_status", label: "Pembayaran", nowrap: true },
        ],
      },
      {
        key: "complaints",
        title: "Komplain",
        origin: "live",
        columns: [
          { key: "complaint_number", label: "Komplain", nowrap: true },
          { key: "order_number", label: "Order", nowrap: true },
          { key: "status", label: "Status", nowrap: true },
          { key: "category", label: "Kategori" },
          { key: "description", label: "Deskripsi" },
        ],
      },
    ],
  },
  {
    kind: "hrm",
    name: "HRM",
    group: "Kelompok 12",
    envVar: "HRM_BASE_URL",
    inbound: ["Reservasi anggaran gaji", "Payroll accrual per cost center"],
    outbound: ["Sisa anggaran per cost center", "Status pembayaran payroll", "Keputusan persetujuan"],
    sections: [
      {
        key: "employees",
        title: "Karyawan",
        origin: "live",
        columns: [
          { key: "employee_code", label: "Kode", nowrap: true },
          { key: "full_name", label: "Nama" },
          { key: "department_name", label: "Departemen" },
          { key: "cost_center", label: "Cost center", nowrap: true },
          { key: "position_title", label: "Jabatan" },
          { key: "status", label: "Status", nowrap: true },
        ],
      },
      {
        key: "manpower",
        title: "Permintaan tenaga kerja",
        origin: "live",
        columns: [
          { key: "request_code", label: "Permintaan", nowrap: true },
          { key: "requester_system", label: "Peminta", nowrap: true },
          { key: "department_name", label: "Departemen" },
          { key: "cost_center", label: "Cost center", nowrap: true },
          { key: "headcount", label: "Orang", numeric: true },
          { key: "hiring_status", label: "Rekrutmen", nowrap: true },
        ],
      },
    ],
  },
  {
    kind: "scm",
    name: "SCM",
    group: "Kelompok 8",
    envVar: "SCM_BASE_URL",
    inbound: ["PO dan goods receipt", "Tagihan supplier (three-way match)", "Biaya produksi dan konsumsi bahan", "Permintaan debit note"],
    outbound: ["Status tagihan vendor", "Debit note supplier", "Sisa anggaran bahan", "Keputusan persetujuan"],
    sections: [
      {
        key: "products",
        title: "Produk",
        origin: "live",
        columns: [
          { key: "product_id", label: "Produk", nowrap: true },
          { key: "name", label: "Nama" },
          { key: "category", label: "Kategori", nowrap: true },
          { key: "finished_stock", label: "Stok jadi", numeric: true },
          { key: "price", label: "Harga", money: true },
        ],
      },
      {
        key: "purchase_orders",
        title: "Purchase order yang diterima",
        origin: "cermin",
        columns: [
          { key: "po_code", label: "PO", nowrap: true },
          { key: "supplier_code", label: "Pemasok", nowrap: true },
          { key: "total_minor", label: "Total", money: true },
          { key: "created_at", label: "Diterima", nowrap: true, datetime: true },
        ],
      },
      {
        key: "goods_receipts",
        title: "Goods receipt yang diterima",
        origin: "cermin",
        columns: [
          { key: "gr_code", label: "Goods receipt", nowrap: true },
          { key: "po_code", label: "PO", nowrap: true },
          { key: "ownership", label: "Kepemilikan", nowrap: true },
          { key: "created_at", label: "Diterima", nowrap: true, datetime: true },
        ],
      },
      {
        key: "vendor_bills",
        title: "Tagihan vendor",
        origin: "cermin",
        columns: [
          { key: "bill_no", label: "Tagihan", nowrap: true },
          { key: "po_code", label: "PO", nowrap: true },
          { key: "bill_date", label: "Tanggal", nowrap: true },
          { key: "payable_minor", label: "Nilai", money: true },
          { key: "paid_minor", label: "Dibayar", money: true },
          { key: "status", label: "Status", nowrap: true },
        ],
      },
    ],
  },
];

const route = useRoute();
const { state, load } = useIntegrations(PARTNERS.map((partner) => partner.kind));
const current = computed(() => PARTNERS.find((partner) => partner.kind === route.params.kind) ?? PARTNERS[0]);

type Connection = "loading" | "online" | "offline" | "error";
function connection(partner: Partner): Connection {
  const s = state[partner.kind];
  if (s.problem) return "error";
  if (!s.data) return "loading";
  const live = partner.sections.filter((section) => section.origin === "live");
  return live.some((section) => s.data?.sections[section.key]?.ok) ? "online" : "offline";
}
const LABEL: Record<Connection, string> = {
  loading: "Memeriksa…",
  online: "Terhubung",
  offline: "Tidak terhubung",
  error: "Galat",
};
const fetchedAt = (partner: Partner) => {
  const value = state[partner.kind].data?.fetched_at;
  return value ? new Date(value).toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }) : "";
};
const offlineReason = computed(() => {
  const data = state[current.value.kind].data;
  const failed = current.value.sections.find((section) => section.origin === "live" && data?.sections[section.key]?.ok === false);
  return failed ? data?.sections[failed.key]?.error?.message : "";
});
const visibleSections = computed(() =>
  current.value.sections.filter((section) => section.origin === "cermin" || connection(current.value) !== "offline"),
);
</script>

<template>
  <section class="partners" aria-label="Status koneksi mitra">
    <RouterLink
      v-for="partner in PARTNERS"
      :key="partner.kind"
      :to="`/integrasi/${partner.kind}`"
      class="partner-card"
      :class="{ active: partner.kind === current.kind }"
      :aria-current="partner.kind === current.kind ? 'page' : undefined"
    >
      <span class="partner-name">{{ partner.name }} <span class="muted">· {{ partner.group }}</span></span>
      <span class="conn" :class="`is-${connection(partner)}`">
        <span class="dot" aria-hidden="true"></span>{{ LABEL[connection(partner)] }}
      </span>
      <span class="muted small">{{ fetchedAt(partner) ? `Dicek ${fetchedAt(partner)}` : " " }}</span>
    </RouterLink>
  </section>

  <section class="card flow" :aria-label="`Pertukaran data dengan ${current.name}`">
    <div>
      <h2>{{ current.name }} → Keuangan</h2>
      <ul>
        <li v-for="item in current.inbound" :key="item">{{ item }}</li>
      </ul>
    </div>
    <div>
      <h2>Keuangan → {{ current.name }}</h2>
      <ul>
        <li v-for="item in current.outbound" :key="item">{{ item }}</li>
      </ul>
    </div>
    <button class="btn ghost small" type="button" :disabled="state[current.kind].loading" @click="load(current.kind)">
      {{ state[current.kind].loading ? "Memuat…" : "Muat ulang" }}
    </button>
  </section>

  <p v-if="state[current.kind].problem" class="alert" role="alert">
    <strong>{{ state[current.kind].problem?.code }}</strong> {{ state[current.kind].problem?.message }}
    <span class="rid">request_id: {{ state[current.kind].problem?.request_id }}</span>
  </p>

  <section v-if="connection(current) === 'offline'" class="offline" role="status">
    <h2>{{ current.name }} belum terhubung</h2>
    <p>
      Server {{ current.name }} di alamat <code>{{ current.envVar }}</code> tidak menjawab. Data live muncul otomatis
      saat server {{ current.name }} menyala; klik Muat ulang untuk mencoba lagi.
    </p>
    <p class="muted small">Detail: {{ offlineReason }}</p>
  </section>

  <SectionTable
    v-for="section in visibleSections"
    :key="`${current.kind}-${section.key}`"
    :title="section.title"
    :source="current.name"
    :origin="section.origin"
    :section="state[current.kind].data?.sections[section.key]"
    :columns="section.columns"
    :loading="state[current.kind].loading"
  />
</template>
