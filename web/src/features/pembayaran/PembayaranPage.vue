<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { RouterLink } from "vue-router";

import { createPayment, fetchPaymentObligations, fetchPayments, ProblemError } from "../../api";
import StatusBadge from "../../components/StatusBadge.vue";
import TablePager from "../../components/TablePager.vue";
import { format, moneyCell, SECOND_APPROVER_THRESHOLD } from "../../format";
import { paymentType } from "../../status";
import { clearSession, loadDashboard, session } from "../../store";
import type { Paged, PaymentObligation, PaymentRecord, Problem } from "../../types";

const TYPES = [
  { value: "all", label: "Semua jenis" },
  { value: "INVOICE", label: "Penerimaan invoice" },
  { value: "VENDOR_BILL", label: "Bayar tagihan vendor" },
  { value: "PAYROLL", label: "Gaji bersih" },
  { value: "PAYROLL_PPH21", label: "Setor PPh 21" },
  { value: "PAYROLL_BPJS", label: "Setor BPJS" },
];

const today = new Date().toLocaleDateString("en-CA");
const obligations = ref<Paged<PaymentObligation> | null>(null);
const history = ref<Paged<PaymentRecord> | null>(null);
const loading = ref(false);
const problem = ref<Problem | null>(null);
const notice = ref("");
const busy = ref(false);
const selecting = ref(false);

const obligationType = ref("all");
const obligationStatus = ref("all");
const obligationQ = ref("");
const obligationSort = ref("due_date");
const obligationPage = ref(1);

const historyType = ref("all");
const historyStatus = ref("all");
const historyQ = ref("");
const historySort = ref("-paid_on");
const historyPage = ref(1);

const selected = ref<PaymentObligation | null>(null);
const paidOn = ref(today);
const idempotencyKey = ref("");

const isMaker = computed(() => session.clientLabel === "fin-demo");
const obligationPages = computed(() =>
  Math.max(1, Math.ceil((obligations.value?.total ?? 0) / (obligations.value?.per_page ?? 20))),
);
const historyPages = computed(() =>
  Math.max(1, Math.ceil((history.value?.total ?? 0) / (history.value?.per_page ?? 20))),
);

function toProblem(error: unknown): Problem {
  if (error instanceof ProblemError) {
    if (error.problem.code === "UNAUTHORIZED") clearSession(true);
    return error.problem;
  }
  return { code: "NETWORK_ERROR", message: "API tidak dapat dijangkau", request_id: "-" };
}

async function loadObligations() {
  try {
    obligations.value = await fetchPaymentObligations(session.token, {
      referenceType: obligationType.value,
      status: obligationStatus.value,
      q: obligationQ.value,
      sort: obligationSort.value,
      page: obligationPage.value,
      perPage: 20,
    });
    if (selected.value) {
      const current = obligations.value.items.find(
        (item) =>
          item.reference_type === selected.value?.reference_type &&
          item.reference_id === selected.value?.reference_id,
      );
      selected.value = current ?? null;
      if (!current) idempotencyKey.value = "";
    }
  } catch (error) {
    problem.value = toProblem(error);
  }
}

async function loadHistory() {
  try {
    history.value = await fetchPayments(session.token, {
      referenceType: historyType.value,
      status: historyStatus.value,
      q: historyQ.value,
      sort: historySort.value,
      page: historyPage.value,
      perPage: 20,
    });
  } catch (error) {
    problem.value = toProblem(error);
  }
}

async function loadAll() {
  loading.value = true;
  problem.value = null;
  await Promise.all([loadObligations(), loadHistory()]);
  loading.value = false;
}

function applyObligationFilter() {
  obligationPage.value = 1;
  selected.value = null;
  idempotencyKey.value = "";
  notice.value = "";
  loading.value = true;
  problem.value = null;
  void loadObligations().finally(() => {
    loading.value = false;
  });
}

function applyHistoryFilter() {
  historyPage.value = 1;
  loading.value = true;
  problem.value = null;
  void loadHistory().finally(() => {
    loading.value = false;
  });
}

function changeObligationPage(page: number) {
  obligationPage.value = page;
  void loadObligations();
}

function changeHistoryPage(page: number) {
  historyPage.value = page;
  void loadHistory();
}

function context(item: PaymentObligation): string {
  if (item.customer_id) return item.customer_id;
  if (item.po_code) return `PO ${item.po_code}`;
  if (item.period) return `Periode ${item.period}`;
  return "-";
}

function obligationDate(item: PaymentObligation): string {
  return item.due_date ?? item.bill_date ?? (item.period ? `${item.period}-01` : "-");
}

function pendingBadge(item: PaymentObligation): string {
  if (!item.pending_payment) return "Belum dicatat";
  if (item.pending_payment.amount_minor > SECOND_APPROVER_THRESHOLD) {
    return item.pending_payment.first_checker ? "Menunggu checker ke-2 · 1/2" : "Menunggu checker · 0/2";
  }
  return "Menunggu 1 checker";
}

function paymentBadge(record: PaymentRecord): string {
  if (record.status === "PENDING") {
    if (record.amount_minor > SECOND_APPROVER_THRESHOLD) return record.first_checker ? "1/2" : "0/2";
    return "Menunggu 1 checker";
  }
  return record.status;
}

function checkerLabel(record: PaymentRecord): string {
  if (record.checker) return record.checker;
  if (record.first_checker) return `${record.first_checker} (1/2)`;
  return "-";
}

async function selectObligation(item: PaymentObligation) {
  if (selecting.value) return;
  selected.value = item;
  paidOn.value = today;
  idempotencyKey.value = "";
  notice.value = "";
  problem.value = null;
  if (item.pending_payment || !isMaker.value) return;
  selecting.value = true;
  try {
    const existing = await fetchPayments(session.token, {
      referenceType: item.reference_type,
      referenceId: item.reference_id,
      page: 1,
      perPage: 1,
    });
    idempotencyKey.value =
      `payment:${item.reference_type}:${item.reference_id}:${existing.total + 1}`;
  } catch (error) {
    problem.value = toProblem(error);
  } finally {
    selecting.value = false;
  }
}

async function submitPayment() {
  const item = selected.value;
  if (!item || !isMaker.value || item.pending_payment || !idempotencyKey.value || busy.value) return;
  busy.value = true;
  problem.value = null;
  notice.value = "";
  try {
    const result = await createPayment(
      session.token,
      {
        reference_type: item.reference_type,
        reference_id: item.reference_id,
        paid_on: paidOn.value,
        amount_minor: item.outstanding_minor,
      },
      idempotencyKey.value,
    );
    notice.value = `Pembayaran #${result.payment_id} untuk ${item.reference_id} dicatat dan menunggu checker.`;
    selected.value = null;
    idempotencyKey.value = "";
    paidOn.value = today;
    await Promise.all([loadObligations(), loadHistory(), loadDashboard({}, true)]);
  } catch (error) {
    problem.value = toProblem(error);
    await Promise.all([loadObligations(), loadHistory()]);
  } finally {
    busy.value = false;
  }
}

let events: EventSource | null = null;
onMounted(async () => {
  await loadAll();
  events = new EventSource(`/v1/approvals/stream?token=${encodeURIComponent(session.token)}`);
  events.onmessage = () => {
    void loadAll();
  };
});
onUnmounted(() => events?.close());
</script>

<template>
  <p v-if="problem" class="alert" role="alert">
    <strong>{{ problem.code }}</strong> {{ problem.message }}
    <span class="rid">{{ problem.request_id }}</span>
  </p>
  <p v-if="notice" class="notice" role="status">
    {{ notice }} <RouterLink to="/persetujuan">Lihat di Persetujuan</RouterLink>
  </p>
  <p v-if="loading" class="status">Memuat pembayaran…</p>

  <section class="grid-2" aria-label="Pencatatan pembayaran">
    <div class="panel">
      <header class="panel-head">
        <div>
          <h2 id="obligations-title">Daftar kewajiban</h2>
          <p class="panel-sub">Pilih kewajiban yang pembayarannya akan dicatat oleh maker.</p>
        </div>
        <span class="count">{{ obligations?.total ?? 0 }} kewajiban</span>
      </header>

      <form class="toolbar" style="padding: 14px 20px" @submit.prevent="applyObligationFilter">
        <label>
          Jenis
          <select v-model="obligationType" @change="applyObligationFilter">
            <option v-for="type in TYPES" :key="type.value" :value="type.value">{{ type.label }}</option>
          </select>
        </label>
        <label>
          Status
          <select v-model="obligationStatus" @change="applyObligationFilter">
            <option value="all">Semua kewajiban</option>
            <option value="available">Belum dicatat</option>
            <option value="pending">Menunggu checker</option>
          </select>
        </label>
        <label>
          Urutan
          <select v-model="obligationSort" @change="applyObligationFilter">
            <option value="due_date">Jatuh tempo terdekat</option>
            <option value="-outstanding_minor">Sisa terbesar</option>
            <option value="outstanding_minor">Sisa terkecil</option>
            <option value="reference_id">Referensi A–Z</option>
          </select>
        </label>
        <label>
          Cari
          <input v-model="obligationQ" type="search" placeholder="Referensi atau konteks" />
        </label>
        <button class="btn" type="submit">Terapkan</button>
      </form>

      <p v-if="!obligations || obligations.total === 0" class="panel-empty">
        Tidak ada kewajiban dengan sisa tagihan untuk filter ini.
      </p>
      <template v-else>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Jenis</th>
                <th scope="col">Referensi</th>
                <th scope="col">Konteks</th>
                <th scope="col" class="num">Sisa</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in obligations.items"
                :key="`${item.reference_type}:${item.reference_id}`"
              >
                <td class="nowrap">{{ paymentType(item.reference_type) }}</td>
                <td>
                  <button
                    class="linklike strong"
                    type="button"
                    :disabled="!!item.pending_payment || selecting"
                    @click="selectObligation(item)"
                  >
                    {{ item.reference_id }}
                  </button>
                  <div class="muted small">{{ obligationDate(item) }}</div>
                </td>
                <td class="nowrap muted">{{ context(item) }}</td>
                <td class="num strong">{{ format(item.outstanding_minor) }}</td>
                <td>
                  <span class="badge warning">{{ pendingBadge(item) }}</span>
                  <div v-if="item.pending_payment" class="muted small">
                    #{{ item.pending_payment.payment_id }} · {{ item.pending_payment.maker }}
                  </div>
                  <div v-else-if="selected?.reference_type === item.reference_type && selected.reference_id === item.reference_id" class="muted small">
                    Dipilih
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <TablePager
          :page="obligationPage"
          :pages="obligationPages"
          :total="obligations.total"
          @update:page="changeObligationPage"
        />
      </template>
    </div>

    <div class="panel" aria-labelledby="record-title">
      <header class="panel-head">
        <div>
          <h2 id="record-title">Catat pembayaran</h2>
          <p class="panel-sub">Maker mencatat sisa kewajiban penuh; checker menyetujui di Persetujuan.</p>
        </div>
      </header>

      <p v-if="!selected" class="panel-empty">Pilih kewajiban di daftar untuk melihat rinciannya.</p>
      <template v-else>
        <div class="panel-note">
          <span><strong>{{ paymentType(selected.reference_type) }}</strong> · {{ selected.reference_id }}</span>
          <span class="muted">{{ context(selected) }} · {{ obligationDate(selected) }}</span>
          <span>Sisa yang dicatat: <strong>{{ moneyCell(selected.outstanding_minor) }}</strong></span>
          <span v-if="selected.pending_payment" class="badge warning">
            {{ pendingBadge(selected) }} — pembayaran #{{ selected.pending_payment.payment_id }}
            oleh {{ selected.pending_payment.maker }}
          </span>
        </div>

        <form v-if="isMaker && !selected.pending_payment" style="display: grid; gap: 14px; padding: 18px 20px" @submit.prevent="submitPayment">
          <label>
            Tanggal pembayaran
            <input v-model="paidOn" type="date" :max="today" required />
          </label>
          <label>
            Nominal
            <input :value="moneyCell(selected.outstanding_minor)" readonly />
          </label>
          <button class="btn" type="submit" :disabled="busy || selecting || !idempotencyKey || !paidOn">
            {{ busy ? "Mencatat…" : selecting ? "Menyiapkan…" : "Catat pembayaran" }}
          </button>
          <p v-if="!idempotencyKey && !selecting" class="muted small">Pilih kembali kewajiban ini untuk menyiapkan pencatatan.</p>
        </form>
        <p v-else-if="!isMaker" class="panel-empty">
          Akun ini hanya dapat memeriksa daftar dan riwayat. Pencatatan dibuat oleh fin-demo.
        </p>
      </template>
    </div>
  </section>

  <section class="panel" aria-labelledby="history-title">
    <header class="panel-head">
      <div>
        <h2 id="history-title">Riwayat pencatatan</h2>
        <p class="panel-sub">Semua payment yang pernah dibuat, termasuk yang sudah disetujui. Approval hanya dilakukan di Persetujuan.</p>
      </div>
      <span class="count">{{ history?.total ?? 0 }} pembayaran</span>
    </header>

    <form class="toolbar" style="padding: 14px 20px" @submit.prevent="applyHistoryFilter">
      <label>
        Jenis
        <select v-model="historyType" @change="applyHistoryFilter">
          <option v-for="type in TYPES" :key="type.value" :value="type.value">{{ type.label }}</option>
        </select>
      </label>
      <label>
        Status
        <select v-model="historyStatus" @change="applyHistoryFilter">
          <option value="all">Semua status</option>
          <option value="PENDING">Menunggu</option>
          <option value="PAID">PAID</option>
          <option value="FAILED">FAILED</option>
        </select>
      </label>
      <label>
        Urutan
        <select v-model="historySort" @change="applyHistoryFilter">
          <option value="-paid_on">Terbaru</option>
          <option value="paid_on">Terlama</option>
          <option value="-amount_minor">Nominal terbesar</option>
          <option value="amount_minor">Nominal terkecil</option>
        </select>
      </label>
      <label>
        Cari
        <input v-model="historyQ" type="search" placeholder="Referensi, maker, atau checker" />
      </label>
      <button class="btn" type="submit">Terapkan</button>
    </form>

    <p v-if="!history || history.total === 0" class="panel-empty">Belum ada pencatatan pembayaran untuk filter ini.</p>
    <template v-else>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Tanggal bayar</th>
              <th scope="col">Jenis</th>
              <th scope="col">Referensi</th>
              <th scope="col" class="num">Nominal</th>
              <th scope="col">Maker</th>
              <th scope="col">Checker</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="record in history.items" :key="record.payment_id">
              <td class="nowrap muted">#{{ record.payment_id }}</td>
              <td class="nowrap muted">{{ record.paid_on }}</td>
              <td class="nowrap">{{ paymentType(record.reference_type) }}</td>
              <td class="nowrap strong">{{ record.reference_id }}</td>
              <td class="num strong">{{ format(record.amount_minor) }}</td>
              <td class="nowrap">{{ record.maker }}</td>
              <td class="nowrap">
                {{ checkerLabel(record) }}
                <div v-if="record.approved_at" class="muted small">{{ new Date(record.approved_at).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" }) }}</div>
              </td>
              <td>
                <StatusBadge v-if="record.status !== 'PENDING'" :code="record.status" />
                <span v-else class="badge warning">{{ paymentBadge(record) }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <TablePager
        :page="historyPage"
        :pages="historyPages"
        :total="history.total"
        @update:page="changeHistoryPage"
      />
    </template>
  </section>
</template>
