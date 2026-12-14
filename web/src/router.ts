import { createRouter, createWebHistory } from "vue-router";

import AnggaranPage from "./features/anggaran/AnggaranPage.vue";
import IntegrasiPage from "./features/integrasi/IntegrasiPage.vue";
import JurnalPage from "./features/jurnal/JurnalPage.vue";
import PembayaranPage from "./features/pembayaran/PembayaranPage.vue";
import PersetujuanPage from "./features/persetujuan/PersetujuanPage.vue";
import PiutangPage from "./features/piutang/PiutangPage.vue";
import RingkasanPage from "./features/ringkasan/RingkasanPage.vue";
import UtangPage from "./features/utang/UtangPage.vue";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/ringkasan" },
    {
      path: "/ringkasan",
      component: RingkasanPage,
      meta: {
        title: "Ringkasan",
        description: "Posisi kas, piutang, utang, dan anggaran, plus hal yang perlu ditindaklanjuti.",
      },
    },
    {
      path: "/persetujuan",
      component: PersetujuanPage,
      meta: {
        title: "Persetujuan",
        description: "Permintaan CRM, HRM, dan SCM yang menunggu keputusan Keuangan, dan pembayaran maker-checker.",
      },
    },
    {
      path: "/piutang",
      component: PiutangPage,
      meta: {
        title: "Piutang",
        description: "Tagihan ke pelanggan yang belum dibayar, dikelompokkan menurut umur.",
      },
    },
    {
      path: "/pembayaran",
      component: PembayaranPage,
      meta: {
        title: "Pembayaran",
        description: "Catat pembayaran dari daftar kewajiban yang masih bersisa, lalu periksa riwayat pencatatannya.",
      },
    },
    {
      path: "/utang",
      component: UtangPage,
      meta: {
        title: "Utang vendor",
        description: "Tagihan vendor dari SCM dan pembayaran yang menunggu persetujuan checker.",
      },
    },
    {
      path: "/anggaran",
      component: AnggaranPage,
      meta: {
        title: "Anggaran & payroll",
        description: "Sisa anggaran per cost center dan payroll dari HRM yang sudah diposting.",
      },
    },
    {
      path: "/jurnal",
      component: JurnalPage,
      meta: {
        title: "Jurnal & audit",
        description: "Jurnal pencatatan ganda: debit dan kredit sama besar, plus jejak siapa mengubah apa.",
      },
    },
    { path: "/integrasi", redirect: "/integrasi/crm" },
    {
      path: "/integrasi/:kind(crm|hrm|scm)",
      component: IntegrasiPage,
      meta: {
        title: "Integrasi mitra",
        description: "Status koneksi ke CRM, HRM, dan SCM, serta data yang dipertukarkan dengan Keuangan.",
        needsDashboard: false,
      },
    },
    { path: "/:pathMatch(.*)*", redirect: "/ringkasan" },
  ],
});
