<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { approvePayment, approveRequest, fetchApprovals, ProblemError, rejectRequest } from "../../api";
import StatusBadge from "../../components/StatusBadge.vue";
import TabBar from "../../components/TabBar.vue";
import { format } from "../../format";
import { paymentType } from "../../status";
import { approvals, clearSession, dashboard, loadDashboard, refreshApprovalCount, session } from "../../store";
import type { Approval, ApprovalList, ApprovalStatus, Problem } from "../../types";

const route = useRoute();
const tab = computed<"menunggu" | "riwayat">(() => (route.query.tab === "riwayat" ? "riwayat" : "menunggu"));

const list = ref<ApprovalList | null>(null);
const loading = ref(false);
const problem = ref<Problem | null>(null);
const notice = ref("");
const busy = ref<string>("");
const rejecting = ref<number | null>(null);
const reason = ref("");
const expanded = ref<number | null>(null);

function toProblem(error: unknown): Problem {
  if (error instanceof ProblemError) {
    if (error.problem.code === "UNAUTHORIZED") clearSession(true);
    return error.problem;
  }
  return { code: "NETWORK_ERROR", message: "API tidak dapat dijangkau", request_id: "-" };
}

async function load() {
  loading.value = true;
  problem.value = null;
  try {
    const status: ApprovalStatus | undefined = tab.value === "menunggu" ? "PENDING" : undefined;
    list.value = await fetchApprovals(session.token, status);
    approvals.pending = list.value.counts.PENDING;
  } catch (error) {
    problem.value = toProblem(error);
  } finally {
    loading.value = false;
  }
}

onMounted(load);
watch(tab, () => {
  notice.value = "";
  void load();
});

const items = computed(() =>
  (list.value?.items ?? []).filter((item) => (tab.value === "menunggu" ? item.status === "PENDING" : item.status !== "PENDING")),
);
const payments = computed(() => dashboard.data?.payments.pending ?? []);

async function approve(item: Approval) {
  busy.value = `a${item.approval_id}`;
  problem.value = null;
  notice.value = "";
  try {
    await approveRequest(session.token, item.approval_id);
    notice.value = `${item.kind_label} ${item.reference} disetujui dan diposting. Konfirmasi dikirim ke ${item.target ?? "pemohon"}; dicoba ulang otomatis bila belum terhubung.`;
    await Promise.all([load(), loadDashboard({}, true)]);
  } catch (error) {
    problem.value = toProblem(error);
  } finally {
    busy.value = "";
  }
}

function startReject(item: Approval) {
  rejecting.value = item.approval_id;
  reason.value = "";
}

async function confirmReject(item: Approval) {
  busy.value = `r${item.approval_id}`;
  problem.value = null;
  notice.value = "";
  try {
    await rejectRequest(session.token, item.approval_id, reason.value.trim());
    notice.value = `${item.kind_label} ${item.reference} ditolak. Alasan dikirim ke ${item.target ?? "pemohon"}; dicoba ulang otomatis bila belum terhubung.`;
    rejecting.value = null;
    await load();
  } catch (error) {
    problem.value = toProblem(error);
  } finally {
    busy.value = "";
  }
}

async function approvePaymentRow(paymentId: number) {
  busy.value = `p${paymentId}`;
  problem.value = null;
  notice.value = "";
  try {
    await approvePayment(session.token, paymentId);
    notice.value = `Pembayaran #${paymentId} disetujui dan dijurnal.`;
    await loadDashboard({}, true);
  } catch (error) {
    problem.value = toProblem(error);
  } finally {
    busy.value = "";
  }
}

const time = (value: string | null) =>
  value ? new Date(value).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" }) : "-";
const fields = (item: Approval) =>
  Object.entries(item.request ?? {}).filter(([, value]) => typeof value !== "object" || value === null);
const lines = (item: Approval) => {
  const value = (item.request ?? {}).items ?? (item.request ?? {}).lines;
  return Array.isArray(value) ? (value as Record<string, unknown>[]) : [];
};

void refreshApprovalCount();
</script>

<template>
  <TabBar
    label="Status persetujuan"
    :tabs="[
      { to: { path: '/persetujuan' }, label: 'Menunggu', active: tab === 'menunggu', count: approvals.pending ?? undefined },
      { to: { path: '/persetujuan', query: { tab: 'riwayat' } }, label: 'Riwayat', active: tab === 'riwayat' },
    ]"
  />

  <p v-if="notice" class="notice" role="status">{{ notice }}</p>
  <p v-if="problem" class="alert" role="alert">
    <strong>{{ problem.code }}</strong> {{ problem.message }}
    <span class="rid">request_id: {{ problem.request_id }}</span>
  </p>

  <section class="panel" aria-labelledby="permintaan-title">
    <header class="panel-head">
      <div>
        <h2 id="permintaan-title">{{ tab === "menunggu" ? "Permintaan mitra menunggu keputusan" : "Riwayat keputusan" }}</h2>
        <p class="panel-sub">
          Permintaan dari CRM, HRM, dan SCM belum diposting sampai disetujui. Setujui memposting dokumen dan jurnal;
          tolak mengirim alasan ke mitra.
        </p>
      </div>
      <button class="btn ghost small" type="button" :disabled="loading" @click="load">
        {{ loading ? "Memuat…" : "Muat ulang" }}
      </button>
    </header>

    <p v-if="loading && !list" class="panel-empty">Memuat permintaan…</p>
    <p v-else-if="items.length === 0" class="panel-empty">
      {{ tab === "menunggu" ? "Tidak ada permintaan yang menunggu. Permintaan baru muncul di sini saat mitra mengirim invoice, tagihan, payroll, atau reservasi anggaran." : "Belum ada keputusan." }}
    </p>

    <ul v-else class="requests">
      <li v-for="item in items" :key="item.approval_id" class="request">
        <div class="request-main">
          <div class="request-title">
            <span class="partner" :class="item.target?.toLowerCase()">{{ item.target ?? "Internal" }}</span>
            <b>{{ item.kind_label }}</b>
            <span class="muted">{{ item.reference }}</span>
          </div>
          <div class="request-meta">
            <span>Diajukan {{ item.requester }} · {{ time(item.submitted_at) }}</span>
            <span v-if="item.decided_at">{{ " · " }}{{ item.status === "APPROVED" ? "Disetujui" : "Ditolak" }} {{ item.decided_by }} · {{ time(item.decided_at) }}</span>
          </div>
          <p v-if="item.reason" class="request-reason">Alasan: {{ item.reason }}</p>
          <button class="linklike" type="button" @click="expanded = expanded === item.approval_id ? null : item.approval_id">
            {{ expanded === item.approval_id ? "Sembunyikan rincian" : "Lihat rincian" }}
          </button>
          <div v-if="expanded === item.approval_id" class="request-detail">
            <dl class="kv">
              <template v-for="[key, value] in fields(item)" :key="key">
                <dt>{{ key }}</dt>
                <dd>{{ value ?? "-" }}</dd>
              </template>
            </dl>
            <table v-if="lines(item).length" class="compact">
              <thead>
                <tr>
                  <th v-for="key in Object.keys(lines(item)[0])" :key="key" scope="col">{{ key }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(line, index) in lines(item)" :key="index">
                  <td v-for="key in Object.keys(lines(item)[0])" :key="key">{{ line[key] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="request-side">
          <span class="request-amount">{{ item.amount_minor === null ? "Nominal dihitung saat posting" : `Rp ${format(item.amount_minor)}` }}</span>
          <template v-if="item.status === 'PENDING'">
            <div v-if="rejecting !== item.approval_id" class="request-actions">
              <button class="btn ghost" type="button" :disabled="!!busy" @click="startReject(item)">Tolak</button>
              <button class="btn" type="button" :disabled="!!busy" @click="approve(item)">
                {{ busy === `a${item.approval_id}` ? "Memposting…" : "Setujui" }}
              </button>
            </div>
            <form v-else class="reject-form" @submit.prevent="confirmReject(item)">
              <label>
                Alasan penolakan
                <input v-model="reason" minlength="3" maxlength="500" required placeholder="Contoh: harga tidak sesuai PO" />
              </label>
              <div class="request-actions">
                <button class="btn ghost" type="button" @click="rejecting = null">Batal</button>
                <button class="btn danger" type="submit" :disabled="reason.trim().length < 3 || !!busy">Kirim penolakan</button>
              </div>
            </form>
          </template>
          <StatusBadge v-else :code="item.status" />
        </div>
      </li>
    </ul>
  </section>

  <section v-if="tab === 'menunggu'" class="panel" aria-labelledby="checker-title">
    <header class="panel-head">
      <div>
        <h2 id="checker-title">Pembayaran internal (maker-checker)</h2>
        <p class="panel-sub">Pembayaran yang dibuat staf Keuangan. Penyetuju harus akun yang berbeda dari pembuatnya.</p>
      </div>
      <span class="count">{{ payments.length }} pembayaran</span>
    </header>
    <p v-if="payments.length === 0" class="panel-empty">Tidak ada pembayaran menunggu persetujuan.</p>
    <div v-else class="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Jenis</th>
            <th scope="col">Referensi</th>
            <th scope="col" class="num">Nominal</th>
            <th scope="col">Maker</th>
            <th scope="col"><span class="sr-only">Aksi</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="payment in payments" :key="payment.payment_id">
            <td class="muted">#{{ payment.payment_id }}</td>
            <td class="nowrap">{{ paymentType(payment.reference_type) }}</td>
            <td class="nowrap strong">{{ payment.reference_id }}</td>
            <td class="num strong">{{ format(payment.amount_minor) }}</td>
            <td class="nowrap">{{ payment.maker }}</td>
            <td class="action-cell">
              <span v-if="payment.maker === session.clientLabel" class="muted small">Dibuat akun ini, tidak bisa disetujui sendiri</span>
              <button v-else class="btn small" type="button" :disabled="!!busy" @click="approvePaymentRow(payment.payment_id)">Setujui</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
