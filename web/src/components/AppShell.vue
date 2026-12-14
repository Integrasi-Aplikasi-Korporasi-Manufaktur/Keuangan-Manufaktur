<script setup lang="ts">
import { computed, onMounted, watch } from "vue";
import { RouterLink, RouterView, useRoute, useRouter } from "vue-router";

import { approvals, clearSession, dashboard, loadDashboard, refreshApprovalCount, session } from "../store";

const NAV = [
  {
    group: "",
    items: [
      { to: "/ringkasan", label: "Ringkasan", match: "/ringkasan" },
      { to: "/persetujuan", label: "Persetujuan", match: "/persetujuan", badge: true },
    ],
  },
  {
    group: "Transaksi",
    items: [
      { to: "/piutang", label: "Piutang", match: "/piutang" },
      { to: "/pembayaran", label: "Pembayaran", match: "/pembayaran" },
      { to: "/utang", label: "Utang vendor", match: "/utang" },
      { to: "/anggaran", label: "Anggaran & payroll", match: "/anggaran" },
    ],
  },
  { group: "Pembukuan", items: [{ to: "/jurnal", label: "Jurnal & audit", match: "/jurnal" }] },
  { group: "Mitra", items: [{ to: "/integrasi/crm", label: "Integrasi", match: "/integrasi" }] },
];

const route = useRoute();
const router = useRouter();
const title = computed(() => (route.meta.title as string | undefined) ?? "Keuangan");
const description = computed(() => (route.meta.description as string | undefined) ?? "");

function currentQuery() {
  return {
    period: typeof route.query.period === "string" ? route.query.period : undefined,
    asOf: typeof route.query.as_of === "string" ? route.query.as_of : undefined,
  };
}

function reload() {
  if (route.meta.needsDashboard === false) return;
  void loadDashboard(currentQuery());
}

onMounted(() => {
  reload();
  void refreshApprovalCount();
});
watch(() => [route.path, route.query.period, route.query.as_of], reload);

function logout() {
  clearSession();
  void router.push("/ringkasan");
}
</script>

<template>
  <div class="shell">
    <aside class="rail">
      <div class="brand">
        <img class="wordmark" src="../assets/img/pjm-mark.webp" alt="" />
        <div class="brandtext">
          <b>Panata Jaya Mandiri</b>
          <span>Divisi Keuangan</span>
        </div>
      </div>

      <nav aria-label="Bagian dashboard">
        <div v-for="section in NAV" :key="section.group" class="nav-group">
          <p v-if="section.group" class="nav-label">{{ section.group }}</p>
          <RouterLink
            v-for="item in section.items"
            :key="item.to"
            :to="item.to"
            :class="{ current: route.path.startsWith(item.match) }"
          >
            {{ item.label }}
            <span v-if="'badge' in item && approvals.pending" class="nav-badge" :aria-label="`${approvals.pending} menunggu`">{{ approvals.pending }}</span>
          </RouterLink>
        </div>
      </nav>

      <div class="rail-foot">
        <span class="session">Masuk sebagai <b>{{ session.clientLabel }}</b></span>
        <button class="btn ghost" type="button" @click="logout">Keluar</button>
      </div>
    </aside>

    <div class="workspace">
      <header class="topbar">
        <p class="org">PT. Panata Jaya Mandiri · Divisi Keuangan</p>
        <a class="topline" href="/docs" target="_blank" rel="noreferrer">Dokumentasi API</a>
      </header>

      <div class="content">
        <header class="page-head">
          <h1>{{ title }}</h1>
          <p v-if="description">{{ description }}</p>
        </header>

        <p v-if="dashboard.problem" class="alert" role="alert">
          <strong>{{ dashboard.problem.code }}</strong> {{ dashboard.problem.message }}
          <span class="rid">request_id: {{ dashboard.problem.request_id }}</span>
        </p>

        <p v-if="dashboard.loading" class="status" role="status">Memuat data…</p>

        <RouterView />
      </div>
    </div>
  </div>
</template>
