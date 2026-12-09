<script setup lang="ts">
import IntegrationHeader from "../../components/IntegrationHeader.vue";
import SectionTable from "../../components/SectionTable.vue";
import type { Column } from "../../types";
import { useIntegration } from "../../integration";

const { data, loading, problem, load } = useIntegration("hrm");

const employeeColumns: Column[] = [
  { key: "employee_code", label: "Kode", nowrap: true },
  { key: "full_name", label: "Nama" },
  { key: "department_name", label: "Departemen" },
  { key: "cost_center", label: "Cost center", nowrap: true },
  { key: "position_title", label: "Jabatan" },
  { key: "status", label: "Status", nowrap: true },
];
const manpowerColumns: Column[] = [
  { key: "request_code", label: "Permintaan", nowrap: true },
  { key: "requester_system", label: "Peminta", nowrap: true },
  { key: "department_name", label: "Departemen" },
  { key: "cost_center", label: "Cost center", nowrap: true },
  { key: "headcount", label: "Orang", numeric: true },
  { key: "hiring_status", label: "Rekrutmen", nowrap: true },
];
</script>

<template>
  <IntegrationHeader
    source="HRM"
    :fetched-at="data?.fetched_at"
    :loading="loading"
    @reload="load"
  />
  <p v-if="problem" class="alert" role="alert">
    <strong>{{ problem.code }}</strong> {{ problem.message }}
    <span class="rid">request_id: {{ problem.request_id }}</span>
  </p>

  <SectionTable
    title="Karyawan HRM"
    origin="live"
    :section="data?.sections.employees"
    :columns="employeeColumns"
    :loading="loading"
  />
  <SectionTable
    title="Permintaan tenaga kerja HRM"
    origin="live"
    :section="data?.sections.manpower"
    :columns="manpowerColumns"
    :loading="loading"
  />
</template>
