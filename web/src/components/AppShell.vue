<script setup lang="ts">
import { computed, onMounted, watch } from "vue";
import { RouterLink, RouterView, useRoute, useRouter } from "vue-router";

import { clearSession, dashboard, loadDashboard, session } from "../store";

const NAV = [
  { to: "/ringkasan", label: "Ringkasan" },
  { to: "/piutang", label: "Piutang" },
  { to: "/utang", label: "Utang" },
  { to: "/pembayaran", label: "Pembayaran" },
  { to: "/anggaran", label: "Anggaran" },
  { to: "/payroll", label: "Payroll" },
  { to: "/jurnal", label: "Jurnal" },
  { to: "/audit", label: "Audit log" },
  { to: "/integrasi/crm", label: "Integrasi CRM" },
  { to: "/integrasi/hrm", label: "Integrasi HRM" },
  { to: "/integrasi/scm", label: "Integrasi SCM" },
];

const route = useRoute();
const router = useRouter();
const title = computed(() => (route.meta.title as string | undefined) ?? "Keuangan");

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

onMounted(reload);
watch(() => [route.query.period, route.query.as_of], reload);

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
        <RouterLink v-for="item in NAV" :key="item.to" :to="item.to">{{ item.label }}</RouterLink>
      </nav>

      <div class="rail-foot">
        <span class="session">Sesi aktif · {{ session.clientLabel }}</span>
        <button class="btn ghost" type="button" @click="logout">Keluar</button>
      </div>
    </aside>

    <div class="workspace">
      <header class="topbar">
        <p class="org">PT Panata Jaya Mandiri</p>
        <a class="topline" href="/docs" target="_blank" rel="noreferrer">Dokumentasi API</a>
      </header>

      <div class="band">
        <img
          class="band-photo"
          src="../assets/img/factory-line.webp"
          alt=""
          width="1280"
          height="853"
        />
        <div class="band-inner">
          <div>
            <h1>{{ title }}</h1>
            <p>PT Panata Jaya Mandiri · Divisi Keuangan</p>
          </div>
          <p class="band-note">Ilustrasi lini perakitan otomotif</p>
        </div>
      </div>

      <div class="content">
        <p v-if="dashboard.problem" class="alert" role="alert">
          <strong>{{ dashboard.problem.code }}</strong> {{ dashboard.problem.message }}
          <span class="rid">request_id: {{ dashboard.problem.request_id }}</span>
        </p>

        <p v-if="dashboard.loading" class="status" role="status">Memuat data…</p>

        <RouterView />
      </div>

      <footer class="credits">
        <p>
          Foto lini perakitan oleh
          <a
            href="https://commons.wikimedia.org/wiki/File:002_Production_line_-_car_assembly_line_in_General_Motors_Manufacturing_Poland_-_Gliwice,_Poland.jpg"
            target="_blank"
            rel="noreferrer"
            >Marek Ślusarczyk</a
          >, CC BY 3.0; foto suku cadang oleh
          <a
            href="https://commons.wikimedia.org/wiki/File:Car_engine_part_shows_details_of_throttle_body_and_surrounding_components_during_a_repair_in_a_garage.jpg"
            target="_blank"
            rel="noreferrer"
            >Shixart1985</a
          >, CC BY 2.0, Wikimedia Commons. Ilustrasi, bukan aset PT Panata Jaya Mandiri.
        </p>
      </footer>
    </div>
  </div>
</template>
