<script setup lang="ts">
import IntegrationHeader from "../../components/IntegrationHeader.vue";
import SectionTable from "../../components/SectionTable.vue";
import type { Column } from "../../types";
import { useIntegration } from "../../integration";

const { data, loading, problem, load } = useIntegration("crm");

const customerColumns: Column[] = [
  { key: "code", label: "Kode", nowrap: true },
  { key: "name", label: "Nama" },
  { key: "customer_type", label: "Tipe", nowrap: true },
  { key: "credit_limit_minor", label: "Limit kredit", money: true },
  { key: "is_active", label: "Aktif", nowrap: true },
];
const orderColumns: Column[] = [
  { key: "order_number", label: "Order", nowrap: true },
  { key: "customer_name", label: "Pelanggan" },
  { key: "status", label: "Status", nowrap: true },
  { key: "total_amount", label: "Total", money: true },
  { key: "payment_status", label: "Pembayaran", nowrap: true },
];
const complaintColumns: Column[] = [
  { key: "complaint_number", label: "Komplain", nowrap: true },
  { key: "order_number", label: "Order", nowrap: true },
  { key: "status", label: "Status", nowrap: true },
  { key: "category", label: "Kategori" },
  { key: "description", label: "Deskripsi" },
];
</script>

<template>
  <IntegrationHeader
    source="CRM"
    :fetched-at="data?.fetched_at"
    :loading="loading"
    @reload="load"
  />
  <p v-if="problem" class="alert" role="alert">
    <strong>{{ problem.code }}</strong> {{ problem.message }}
    <span class="rid">request_id: {{ problem.request_id }}</span>
  </p>

  <SectionTable
    title="Pelanggan CRM"
    origin="live"
    :section="data?.sections.customers"
    :columns="customerColumns"
    :loading="loading"
  />
  <SectionTable
    title="Sales order CRM"
    origin="live"
    :section="data?.sections.sales_orders"
    :columns="orderColumns"
    :loading="loading"
  />
  <SectionTable
    title="Komplain CRM"
    origin="live"
    :section="data?.sections.complaints"
    :columns="complaintColumns"
    :loading="loading"
  />
</template>
