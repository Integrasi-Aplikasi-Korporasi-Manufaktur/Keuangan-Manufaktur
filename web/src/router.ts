import { createRouter, createWebHistory } from "vue-router";

import AuditPage from "./features/audit/AuditPage.vue";
import AnggaranPage from "./features/anggaran/AnggaranPage.vue";
import IntegrasiCrmPage from "./features/integrasi/IntegrasiCrmPage.vue";
import IntegrasiHrmPage from "./features/integrasi/IntegrasiHrmPage.vue";
import IntegrasiScmPage from "./features/integrasi/IntegrasiScmPage.vue";
import JurnalPage from "./features/jurnal/JurnalPage.vue";
import PayrollPage from "./features/payroll/PayrollPage.vue";
import PembayaranPage from "./features/pembayaran/PembayaranPage.vue";
import PiutangPage from "./features/piutang/PiutangPage.vue";
import RingkasanPage from "./features/ringkasan/RingkasanPage.vue";
import UtangPage from "./features/utang/UtangPage.vue";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/ringkasan" },
    { path: "/ringkasan", component: RingkasanPage, meta: { title: "Ringkasan" } },
    { path: "/piutang", component: PiutangPage, meta: { title: "Piutang" } },
    { path: "/utang", component: UtangPage, meta: { title: "Utang vendor" } },
    { path: "/pembayaran", component: PembayaranPage, meta: { title: "Pembayaran" } },
    { path: "/anggaran", component: AnggaranPage, meta: { title: "Anggaran" } },
    { path: "/payroll", component: PayrollPage, meta: { title: "Payroll" } },
    { path: "/jurnal", component: JurnalPage, meta: { title: "Jurnal" } },
    { path: "/audit", component: AuditPage, meta: { title: "Audit log" } },
    { path: "/integrasi/crm", component: IntegrasiCrmPage, meta: { title: "Integrasi CRM", needsDashboard: false } },
    { path: "/integrasi/hrm", component: IntegrasiHrmPage, meta: { title: "Integrasi HRM", needsDashboard: false } },
    { path: "/integrasi/scm", component: IntegrasiScmPage, meta: { title: "Integrasi SCM", needsDashboard: false } },
    { path: "/:pathMatch(.*)*", redirect: "/ringkasan" },
  ],
});
