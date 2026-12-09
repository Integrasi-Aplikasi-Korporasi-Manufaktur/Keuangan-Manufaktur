<script setup lang="ts">
import IntegrationHeader from "../../components/IntegrationHeader.vue";
import SectionTable from "../../components/SectionTable.vue";
import type { Column } from "../../types";
import { useIntegration } from "../../integration";

const { data, loading, problem, load } = useIntegration("scm");

const productColumns: Column[] = [
  { key: "product_id", label: "Produk", nowrap: true },
  { key: "name", label: "Nama" },
  { key: "category", label: "Kategori", nowrap: true },
  { key: "finished_stock", label: "Stok jadi", numeric: true },
  { key: "price", label: "Harga", money: true },
];
const poColumns: Column[] = [
  { key: "po_code", label: "PO", nowrap: true },
  { key: "supplier_code", label: "Pemasok", nowrap: true },
  { key: "total_minor", label: "Total", money: true },
  { key: "created_at", label: "Diterima", nowrap: true },
];
const grColumns: Column[] = [
  { key: "gr_code", label: "Goods receipt", nowrap: true },
  { key: "po_code", label: "PO", nowrap: true },
  { key: "ownership", label: "Kepemilikan", nowrap: true },
  { key: "created_at", label: "Diterima", nowrap: true },
];
const billColumns: Column[] = [
  { key: "bill_no", label: "Tagihan", nowrap: true },
  { key: "po_code", label: "PO", nowrap: true },
  { key: "bill_date", label: "Tanggal", nowrap: true },
  { key: "payable_minor", label: "Nilai", money: true },
  { key: "paid_minor", label: "Dibayar", money: true },
  { key: "status", label: "Status", nowrap: true },
];
</script>

<template>
  <IntegrationHeader
    source="SCM"
    :fetched-at="data?.fetched_at"
    :loading="loading"
    @reload="load"
  />
  <p v-if="problem" class="alert" role="alert">
    <strong>{{ problem.code }}</strong> {{ problem.message }}
    <span class="rid">request_id: {{ problem.request_id }}</span>
  </p>

  <SectionTable
    title="Produk SCM"
    origin="live"
    :section="data?.sections.products"
    :columns="productColumns"
    :loading="loading"
  />
  <SectionTable
    title="Purchase order diterima dari SCM"
    origin="cermin"
    :section="data?.sections.purchase_orders"
    :columns="poColumns"
    :loading="loading"
  />
  <SectionTable
    title="Goods receipt diterima dari SCM"
    origin="cermin"
    :section="data?.sections.goods_receipts"
    :columns="grColumns"
    :loading="loading"
  />
  <SectionTable
    title="Vendor bill dari SCM"
    origin="cermin"
    :section="data?.sections.vendor_bills"
    :columns="billColumns"
    :loading="loading"
  />
</template>
