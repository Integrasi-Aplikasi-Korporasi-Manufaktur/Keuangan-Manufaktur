<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { approvePayment, approveRequest, fetchApprovals, fetchCrmOrderItems, ProblemError, rejectRequest } from "../../api";
import StatusBadge from "../../components/StatusBadge.vue";
import TablePager from "../../components/TablePager.vue";
import TabBar from "../../components/TabBar.vue";
import { format, SECOND_APPROVER_THRESHOLD } from "../../format";
import { paymentType } from "../../status";
import { approvals, clearSession, dashboard, loadDashboard, refreshApprovalCount, session } from "../../store";
import { usePager } from "../../usePager";
import type { Approval, ApprovalList, ApprovalStatus, CrmOrderItem, PendingPayment, Problem } from "../../types";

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

// Permintaan DP hanya membawa nomor sales order, jadi barangnya dibaca dari CRM saat rincian dibuka.
const ORDER_ITEM_KINDS = new Set(["CUSTOMER_ADVANCE", "CUSTOMER_ADVANCE_REFUND"]);
type OrderItemsState = { loading: boolean; items: CrmOrderItem[]; error: string };
const orderItems = ref<Record<string, OrderItemsState>>({});

async function loadOrderItems(item: Approval) {
  const orderNumber = item.reference;
  if (!ORDER_ITEM_KINDS.has(item.kind) || !orderNumber) return;
  const current = orderItems.value[orderNumber];
  if (current && (current.loading || !current.error)) return;
  orderItems.value[orderNumber] = { loading: true, items: [], error: "" };
  try {
    const result = await fetchCrmOrderItems(session.token, orderNumber);
    orderItems.value[orderNumber] = result.ok
      ? { loading: false, items: result.items, error: "" }
      : { loading: false, items: [], error: result.error.message };
  } catch (error) {
    orderItems.value[orderNumber] = { loading: false, items: [], error: toProblem(error).message };
  }
}

function toggle(item: Approval) {
  expanded.value = expanded.value === item.approval_id ? null : item.approval_id;
  if (expanded.value === item.approval_id) void loadOrderItems(item);
}
const orderState = (item: Approval): OrderItemsState | null =>
  ORDER_ITEM_KINDS.has(item.kind) ? (orderItems.value[item.reference ?? ""] ?? null) : null;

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
    // Riwayat mengambil hingga 200 keputusan terbaru (batas API), lalu dipecah 10 per halaman.
    list.value = await fetchApprovals(session.token, status, tab.value === "menunggu" ? undefined : 200);
    approvals.pending = list.value.counts.PENDING;
  } catch (error) {
    problem.value = toProblem(error);
  } finally {
    loading.value = false;
  }
}

let events: EventSource | null = null;
onMounted(async () => {
  await load();
  events = new EventSource(`/v1/approvals/stream?token=${encodeURIComponent(session.token)}`);
  events.onmessage = () => {
    void Promise.all([load(), loadDashboard({}, true)]);
  };
});
onUnmounted(() => events?.close());
watch(tab, () => {
  notice.value = "";
  historyPager.page.value = 1;
  void load();
});

const filtered = computed(() =>
  (list.value?.items ?? []).filter((item) => (tab.value === "menunggu" ? item.status === "PENDING" : item.status !== "PENDING")),
);
// Riwayat: 10 keputusan terbaru per halaman. Menunggu tetap tampil semua agar tidak ada yang terlewat.
const historyPager = usePager(filtered, 10);
const items = computed(() => (tab.value === "riwayat" ? historyPager.rows.value : filtered.value));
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

async function approvePaymentRow(payment: PendingPayment) {
  busy.value = `p${payment.payment_id}`;
  problem.value = null;
  notice.value = "";
  try {
    const result = await approvePayment(session.token, payment);
    notice.value = result.requires_second_approval
      ? "Approve ke-1 tercatat (1/2), belum dijurnal, menunggu checker kedua"
      : `Pembayaran #${payment.payment_id} disetujui dan dijurnal.`;
    await loadDashboard({}, true);
  } catch (error) {
    problem.value = toProblem(error);
  } finally {
    busy.value = "";
  }
}

const time = (value: string | null) =>
  value ? new Date(value).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" }) : "-";
// Rincian payload mitra: label manusiawi, nilai uang Rp dengan pemisah titik.
const LABELS: Record<string, string> = {
  absent_minor: "Potongan absen",
  amount_minor: "Nominal",
  bill_date: "Tanggal tagihan",
  bpjs_minor: "BPJS",
  complaint_id: "Komplain",
  cost_center: "Cost center",
  customer_id: "Pelanggan",
  description: "Deskripsi",
  discount_percent: "Diskon (%)",
  due_date: "Jatuh tempo",
  estimated_salary_minor: "Estimasi gaji per orang",
  external_ref: "Referensi",
  gr_code: "Goods receipt",
  gross_minor: "Gaji kotor",
  headcount: "Jumlah orang",
  invoice_date: "Tanggal invoice",
  invoice_no: "Invoice",
  issued_on: "Tanggal terbit",
  item_code: "Kode barang",
  item_name: "Nama barang",
  kind: "Jenis",
  line_total_minor: "Jumlah",
  lot_no: "Lot",
  manpower_request_id: "Permintaan SDM",
  payroll_run_id: "Run payroll",
  period: "Periode",
  po_code: "PO",
  pph21_minor: "PPh 21",
  product_id: "Kode produk",
  product_name: "Produk",
  qty: "Qty",
  quantity: "Qty",
  received_on: "Tanggal diterima",
  refunded_on: "Tanggal refund",
  sales_order_id: "Sales order",
  subtotal_minor: "Subtotal",
  supplier_code: "Pemasok",
  supplier_invoice_no: "No. tagihan pemasok",
  tax_minor: "PPN",
  term_days: "Termin (hari)",
  total_minor: "Total",
  unit_price_minor: "Harga satuan",
};
const HIDDEN = new Set(["currency", "auto_approval_minor"]);
const isMoney = (key: string) => key.endsWith("_minor");
const PAYROLL_LABELS: Record<string, string> = { amount_minor: "Gaji bersih", total_minor: "Total gaji bersih" };
const label = (key: string, kind = "") =>
  (kind === "PAYROLL_ACCRUAL" ? PAYROLL_LABELS[key] : undefined) ?? LABELS[key] ?? key.replace(/_minor$/, "").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
function display(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "-";
  if (typeof value === "number") return isMoney(key) ? `Rp ${format(value)}` : format(value);
  return String(value);
}
// Skalar yang sama dengan jumlah kolom lines pindah ke baris total tabel.
const MOVED_TO_TOTAL: Record<string, string[]> = {
  PAYROLL_ACCRUAL: ["total_minor", "gross_minor", "bpjs_minor", "pph21_minor"],
  INVOICE: ["subtotal_minor"],
};
const fields = (item: Approval) => {
  const moved = new Set(MOVED_TO_TOTAL[item.kind] ?? []);
  const entries = Object.entries(item.request ?? {}).filter(
    ([key, value]) => !HIDDEN.has(key) && !moved.has(key) && (typeof value !== "object" || value === null),
  );
  return [...entries.filter(([key]) => !isMoney(key)), ...entries.filter(([key]) => isMoney(key))];
};
const lines = (item: Approval) => {
  const value = (item.request ?? {}).items ?? (item.request ?? {}).lines;
  if (Array.isArray(value)) return value as Record<string, unknown>[];
  return (orderState(item)?.items ?? []) as unknown as Record<string, unknown>[];
};
const lineKeys = (item: Approval) => {
  // Gabungan kunci semua baris: item_name bisa hanya ada di sebagian baris.
  const keys = [...new Set(lines(item).flatMap((line) => Object.keys(line)))].filter((key) => !HIDDEN.has(key));
  // Kode lalu nama barang di depan, kolom teks lain, lalu angka uang di belakang.
  const front = ["item_code", "item_name"].filter((key) => keys.includes(key));
  const rest = keys.filter((key) => !front.includes(key));
  return [...front, ...rest.filter((key) => !isMoney(key)), ...rest.filter(isMoney)];
};
const isNumberColumn = (item: Approval, key: string) =>
  lines(item).some((line) => typeof line[key] === "number");
// Harga satuan itu tarif, bukan jumlah, jadi tidak ditotalkan.
const totalFor = (item: Approval, key: string): string | null => {
  if (key === "unit_price_minor" || key === "discount_percent") return null;
  let total = 0;
  let seen = false;
  for (const line of lines(item)) {
    const value = line[key];
    if (typeof value === "number") {
      total += value;
      seen = true;
    }
  }
  return seen ? display(key, total) : null;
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
          <button class="linklike" type="button" @click="toggle(item)">
            {{ expanded === item.approval_id ? "Sembunyikan rincian" : "Lihat rincian" }}
          </button>
          <div v-if="expanded === item.approval_id" class="request-detail">
            <dl class="kv">
              <template v-for="[key, value] in fields(item)" :key="key">
                <dt>{{ label(key, item.kind) }}</dt>
                <dd :class="{ num: typeof value === 'number' }">{{ display(key, value) }}</dd>
              </template>
            </dl>
            <template v-if="orderState(item)">
              <p class="order-items-note">
                Barang pesanan {{ item.reference }}, dibaca langsung dari CRM.
              </p>
              <p v-if="orderState(item)?.loading" class="order-items-note">Memuat barang pesanan dari CRM…</p>
              <p v-else-if="orderState(item)?.error" class="order-items-note warn">
                Barang pesanan belum bisa dimuat: {{ orderState(item)?.error }}
              </p>
            </template>
            <table v-if="lines(item).length" class="compact">
              <thead>
                <tr>
                  <th
                    v-for="key in lineKeys(item)"
                    :key="key"
                    scope="col"
                    :class="{ num: isNumberColumn(item, key) }"
                  >
                    {{ label(key, item.kind) }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(line, index) in lines(item)" :key="index">
                  <td v-for="key in lineKeys(item)" :key="key" :class="{ num: typeof line[key] === 'number' }">
                    {{ display(key, line[key]) }}
                  </td>
                </tr>
              </tbody>
              <tfoot v-if="lines(item).length > 1">
                <tr>
                  <td
                    v-for="(key, index) in lineKeys(item)"
                    :key="`total-${key}`"
                    :class="{ num: isNumberColumn(item, key) }"
                  >
                    <template v-if="index === 0">Total</template>
                    <template v-else>{{ totalFor(item, key) ?? "" }}</template>
                  </td>
                </tr>
              </tfoot>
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
    <TablePager
      v-if="tab === 'riwayat'"
      :page="historyPager.page.value"
      :pages="historyPager.pages.value"
      :total="historyPager.total.value"
      :per-page="historyPager.size"
      @update:page="historyPager.page.value = $event"
    />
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
            <th scope="col">Checker</th>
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
            <td class="nowrap">
              <span class="badge warning">{{ payment.amount_minor > SECOND_APPROVER_THRESHOLD ? (payment.first_checker ? "1/2" : "0/2") : "Menunggu 1 checker" }}</span>
            </td>
            <td class="action-cell">
              <span v-if="payment.maker === session.clientLabel" class="muted small">Dibuat akun ini</span>
              <span v-else-if="payment.first_checker === session.clientLabel" class="muted small">Sudah disetujui akun ini</span>
              <button v-else class="btn small" type="button" :disabled="!!busy" @click="approvePaymentRow(payment)">Setujui</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
