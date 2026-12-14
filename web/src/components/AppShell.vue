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
      { to: "/utang", label: "Utang & pembayaran", match: "/utang" },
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
        <svg class="mark" viewBox="0 0 40 40" aria-hidden="true">
          <circle cx="20" cy="20" r="11" fill="none" stroke="currentColor" stroke-width="2.6" />
          <circle cx="20" cy="20" r="3" fill="currentColor" />
          <g stroke="currentColor" stroke-width="2.4" stroke-linecap="round">
            <path d="M20 3v6M20 31v6M3 20h6M31 20h6M8 8l4.2 4.2M27.8 27.8L32 32M32 8l-4.2 4.2M12.2 27.8L8 32" />
          </g>
        </svg>
        <div class="brandtext">
          <b>Panata Jaya</b>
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
        <p class="org">PT Panata Jaya Mandiri · Divisi Keuangan</p>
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
