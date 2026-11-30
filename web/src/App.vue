<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

type Line = { account: string; debit: number; credit: number };
type Entry = { period: string; date: string; memo: string; lines: Line[] };
type AuditEvent = {
  who: string;
  what: string;
  before: unknown;
  after: unknown;
  request_id: string;
};
type ProfitLoss = {
  period: string;
  revenue_minor: number;
  profit_minor: number;
};
type BalanceSheet = {
  as_of: string;
  total_assets_minor: number;
  total_liabilities_equity_minor: number;
  balanced: boolean;
};
type Summary = {
  cash_minor: number;
  receivables_minor: number;
  payables_minor: number;
  pending_payments_count: number;
  pending_payments_minor: number;
  budget_remaining_minor: number;
  period_status: string;
};
type ReceivableCustomer = {
  customer_id: string;
  buckets_minor: Record<string, number>;
  overdue_minor: number;
  outstanding_minor: number;
};
type Receivables = {
  as_of: string;
  buckets_minor: Record<string, number>;
  customers: ReceivableCustomer[];
};
type Bill = {
  bill_no: string;
  po_code: string;
  bill_date: string;
  payable_minor: number;
  paid_minor: number;
  outstanding_minor: number;
  status: string;
};
type PendingPayment = {
  payment_id: number;
  reference_type: string;
  reference_id: string;
  paid_on: string;
  amount_minor: number;
  maker: string;
};
type PayrollAccrual = {
  run_id: string;
  period: string;
  total_minor: number;
  paid_minor: number;
  status: string;
  payment_status: string;
};
type Dashboard = {
  period: string;
  as_of: string;
  summary: Summary;
  receivables: Receivables;
  payables: { outstanding_minor: number; bills: Bill[] };
  payments: { pending: PendingPayment[]; pending_count: number; pending_minor: number };
  budgets: Record<string, number>;
  payroll: { accruals: PayrollAccrual[]; outstanding_minor: number };
  journal: Entry[];
  audit: AuditEvent[];
  profit_loss: ProfitLoss;
  balance_sheet: BalanceSheet;
};

const BUCKETS = ["0-30", "31-60", "61-90", ">90"] as const;
type Problem = { code: string; message: string; request_id: string };

const TOKEN_KEY = "keuangan.token";
const CLIENT_KEY = "keuangan.client";
const CLIENTS = ["fin-demo", "crm-kel7", "scm-kel8", "hrm-kel12"];

const token = ref(sessionStorage.getItem(TOKEN_KEY) ?? "");
const clientId = ref("fin-demo");
const clientLabel = ref(sessionStorage.getItem(CLIENT_KEY) ?? "fin-demo");
const secret = ref("demo");
const period = ref("");
const asOf = ref("");
const limit = ref(50);
const data = ref<Dashboard | null>(null);
const problem = ref<Problem | null>(null);
const loading = ref(false);
let loadSeq = 0;

const empty = computed(
  () => data.value !== null && data.value.journal.length === 0 && data.value.audit.length === 0,
);
const balanced = computed(() => data.value?.balance_sheet.balanced ?? false);
const imbalance = computed(() => {
  if (!data.value) return 0;
  const sheet = data.value.balance_sheet;
  return Math.abs(sheet.total_assets_minor - sheet.total_liabilities_equity_minor);
});
const periodLabel = computed(
  () => period.value || data.value?.profit_loss.period || asOf.value || "terbaru",
);
const money = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 0 });
const format = (value: number) => money.format(value);
const lineAmount = (line: Line) =>
  line.debit ? `D ${format(line.debit)}` : line.credit ? `K ${format(line.credit)}` : "-";

function failure(code: string, message: string, requestId: string): Problem {
  return { code, message, request_id: requestId || "-" };
}

async function parseProblem(response: Response): Promise<Problem> {
  const requestId = response.headers.get("X-Request-ID") ?? "";
  const body = (await response.json().catch(() => null)) as { error?: Problem } | null;
  if (body?.error) return body.error;
  return failure("HTTP_ERROR", `HTTP ${response.status}`, requestId);
}

function logout(message = "") {
  loadSeq++;
  loading.value = false;
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(CLIENT_KEY);
  token.value = "";
  clientLabel.value = "fin-demo";
  data.value = null;
  problem.value = message ? failure("UNAUTHORIZED", message, "") : null;
}

async function load() {
  const seq = ++loadSeq;
  loading.value = true;
  problem.value = null;
  const query = new URLSearchParams();
  if (period.value) query.set("period", period.value);
  if (asOf.value) query.set("as_of", asOf.value);
  query.set("limit", String(limit.value));
  try {
    const response = await fetch(`/v1/dashboard?${query}`, {
      headers: { Authorization: `Bearer ${token.value}` },
    });
    if (seq !== loadSeq) return;
    if (response.status === 401) {
      const expired = await parseProblem(response);
      logout();
      problem.value = expired;
      return;
    }
    if (!response.ok) {
      problem.value = await parseProblem(response);
      data.value = null;
      return;
    }
    data.value = (await response.json()) as Dashboard;
  } catch {
    if (seq !== loadSeq) return;
    problem.value = failure("NETWORK_ERROR", "API tidak dapat dijangkau", "");
    data.value = null;
  } finally {
    if (seq === loadSeq) loading.value = false;
  }
}

async function login() {
  loading.value = true;
  problem.value = null;
  try {
    const response = await fetch("/oauth/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client_id: clientId.value, client_secret: secret.value }),
    });
    if (!response.ok) {
      problem.value = await parseProblem(response);
      return;
    }
    const body = (await response.json()) as { access_token: string };
    sessionStorage.setItem(TOKEN_KEY, body.access_token);
    sessionStorage.setItem(CLIENT_KEY, clientId.value);
    token.value = body.access_token;
    clientLabel.value = clientId.value;
    await load();
  } catch {
    problem.value = failure("NETWORK_ERROR", "API tidak dapat dijangkau", "");
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  if (token.value) void load();
});
</script>

<template>
  <main v-if="!token" class="login-page">
    <div class="login-shell">
      <div class="login-card">
        <section class="login-form" aria-label="Masuk dashboard">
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

          <p class="org">PT Panata Jaya Mandiri</p>
          <h1>Keuangan</h1>
          <h2>Masuk</h2>
          <p class="lead">Token demo per divisi. Secret bawaan <code>demo</code>.</p>

          <p v-if="problem" class="alert" role="alert">
            <strong>{{ problem.code }}</strong> {{ problem.message }}
            <span class="rid">request_id: {{ problem.request_id }}</span>
          </p>

          <form class="auth-form" @submit.prevent="login">
            <label>
              Klien
              <select v-model="clientId">
                <option v-for="client in CLIENTS" :key="client" :value="client">{{ client }}</option>
              </select>
            </label>
            <label>
              Secret
              <input v-model="secret" type="password" autocomplete="current-password" required />
            </label>
            <button class="btn" type="submit" :disabled="loading">
              {{ loading ? "Memeriksa…" : "Masuk" }}
            </button>
          </form>
        </section>

        <figure class="login-visual">
          <img
            src="./assets/img/parts.webp"
            alt="Komponen throttle body pada mesin kendaraan"
            width="1280"
            height="853"
          />
          <figcaption>
            Ilustrasi suku cadang otomotif. Foto: Shixart1985, CC BY 2.0, Wikimedia Commons.
          </figcaption>
        </figure>
      </div>
    </div>

    <footer class="credits login-credits">
      <p>
        Foto lini perakitan oleh Marek Ślusarczyk, CC BY 3.0; foto suku cadang oleh Shixart1985,
        CC BY 2.0, Wikimedia Commons. Ikon gear digambar untuk proyek ini.
      </p>
    </footer>
  </main>

  <div v-else class="shell">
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
        <a href="#ringkasan">Ringkasan</a>
        <a href="#piutang">Piutang</a>
        <a href="#utang">Utang</a>
        <a href="#pembayaran">Pembayaran</a>
        <a href="#jurnal">Jurnal</a>
        <a href="#audit">Audit log</a>
      </nav>

      <div class="rail-foot">
        <span class="session">Sesi aktif · {{ clientLabel }}</span>
        <button class="btn ghost" type="button" @click="logout()">Keluar</button>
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
          src="./assets/img/factory-line.webp"
          alt=""
          width="1280"
          height="853"
        />
        <div class="band-inner">
          <div>
            <h1>Keuangan</h1>
            <p>
              Periode {{ periodLabel }} ·
              {{ asOf || data?.balance_sheet.as_of || "hari ini" }}
            </p>
          </div>
          <p class="band-note">Ilustrasi lini perakitan otomotif</p>
        </div>
      </div>

      <div class="content">
        <!-- Batas limit sengaja divalidasi server agar envelope error tampil utuh. -->
        <form class="filters" novalidate @submit.prevent="load">
          <label>
            Periode
            <input v-model="period" placeholder="YYYY-MM" />
          </label>
          <label>
            Per tanggal
            <input v-model="asOf" type="date" />
          </label>
          <label>
            Limit audit
            <input v-model.number="limit" type="number" min="1" max="200" />
          </label>
          <button class="btn" type="submit" :disabled="loading">
            {{ loading ? "Memuat…" : "Terapkan" }}
          </button>
        </form>

        <p v-if="problem" class="alert" role="alert">
          <strong>{{ problem.code }}</strong> {{ problem.message }}
          <span class="rid">request_id: {{ problem.request_id }}</span>
        </p>

        <p v-if="loading" class="status" role="status">Memuat data…</p>

        <template v-else-if="data">
          <section id="ringkasan" class="summary" aria-labelledby="ringkasan-title">
            <div class="summary-main">
              <h2 id="ringkasan-title">Laba bersih</h2>
              <p class="figure">
                <span class="cur">Rp</span>{{ format(data.profit_loss.profit_minor) }}
              </p>
              <p class="badge" :class="{ bad: !balanced }">
                <span class="dot" aria-hidden="true"></span>
                {{ balanced ? "Neraca seimbang" : `Selisih Rp ${format(imbalance)}` }}
              </p>
              <p class="basis">
                Periode {{ data.profit_loss.period }} · per {{ data.balance_sheet.as_of }}
              </p>
            </div>

            <dl class="facts">
              <div>
                <dt>Pendapatan</dt>
                <dd>Rp {{ format(data.profit_loss.revenue_minor) }}</dd>
              </div>
              <div>
                <dt>Total aset</dt>
                <dd>Rp {{ format(data.balance_sheet.total_assets_minor) }}</dd>
              </div>
              <div>
                <dt>Liabilitas + ekuitas</dt>
                <dd>Rp {{ format(data.balance_sheet.total_liabilities_equity_minor) }}</dd>
              </div>
            </dl>

            <dl class="metrics">
              <div>
                <dt>Kas</dt>
                <dd>Rp {{ format(data.summary.cash_minor) }}</dd>
              </div>
              <div>
                <dt>Piutang</dt>
                <dd>Rp {{ format(data.summary.receivables_minor) }}</dd>
              </div>
              <div>
                <dt>Utang vendor</dt>
                <dd>Rp {{ format(data.summary.payables_minor) }}</dd>
              </div>
              <div>
                <dt>Anggaran tersisa</dt>
                <dd>Rp {{ format(data.summary.budget_remaining_minor) }}</dd>
              </div>
              <div>
                <dt>Payroll belum dibayar</dt>
                <dd>Rp {{ format(data.payroll.outstanding_minor) }}</dd>
              </div>
              <div>
                <dt>Status periode</dt>
                <dd>
                  <span class="badge" :class="{ neutral: data.summary.period_status !== 'OPEN' }">
                    {{ data.summary.period_status }}
                  </span>
                </dd>
              </div>
            </dl>
          </section>

          <section id="piutang" class="panel" aria-labelledby="piutang-title">
            <header class="panel-head">
              <h2 id="piutang-title">Piutang</h2>
              <span class="count">{{ data.receivables.customers.length }} pelanggan</span>
            </header>
            <div class="aging">
              <div v-for="bucket in BUCKETS" :key="bucket" class="aging-item">
                <span>{{ bucket }} hari</span>
                <b>Rp {{ format(data.receivables.buckets_minor[bucket] ?? 0) }}</b>
              </div>
            </div>
            <p v-if="data.receivables.customers.length === 0" class="panel-empty">
              Belum ada piutang. Coba periode atau tanggal lain.
            </p>
            <div v-else class="table-wrap">
              <table class="table-secondary">
                <thead>
                  <tr>
                    <th scope="col">Pelanggan</th>
                    <th scope="col" class="num">0-30</th>
                    <th scope="col" class="num">31-60</th>
                    <th scope="col" class="num">61-90</th>
                    <th scope="col" class="num">&gt;90</th>
                    <th scope="col" class="num">Total</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="customer in data.receivables.customers" :key="customer.customer_id">
                    <td class="nowrap">{{ customer.customer_id }}</td>
                    <td v-for="bucket in BUCKETS" :key="bucket" class="num">
                      {{ format(customer.buckets_minor[bucket] ?? 0) }}
                    </td>
                    <td class="num strong">{{ format(customer.outstanding_minor) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section id="utang" class="panel" aria-labelledby="utang-title">
            <header class="panel-head">
              <h2 id="utang-title">Utang vendor</h2>
              <span class="count">{{ data.payables.bills.length }} tagihan</span>
            </header>
            <p v-if="data.payables.bills.length === 0" class="panel-empty">
              Belum ada utang vendor. Coba periode lain.
            </p>
            <div v-else class="table-wrap">
              <table class="table-secondary">
                <thead>
                  <tr>
                    <th scope="col">Tagihan</th>
                    <th scope="col" class="po-cell">PO</th>
                    <th scope="col">Tanggal</th>
                    <th scope="col" class="num">Sisa</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="bill in data.payables.bills" :key="bill.bill_no">
                    <td class="nowrap">{{ bill.bill_no }}</td>
                    <td class="nowrap po-cell">{{ bill.po_code }}</td>
                    <td class="nowrap muted">{{ bill.bill_date }}</td>
                    <td class="num strong">{{ format(bill.outstanding_minor) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section id="pembayaran" class="panel" aria-labelledby="pembayaran-title">
            <header class="panel-head">
              <h2 id="pembayaran-title">Pembayaran menunggu</h2>
              <span class="count">{{ data.payments.pending_count }} pembayaran</span>
            </header>
            <p v-if="data.payments.pending.length === 0" class="panel-empty">
              Tidak ada pembayaran menunggu persetujuan.
            </p>
            <div v-else class="table-wrap">
              <table class="table-secondary">
                <thead>
                  <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Referensi</th>
                    <th scope="col">Tanggal</th>
                    <th scope="col" class="num">Nominal</th>
                    <th scope="col">Maker</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="payment in data.payments.pending" :key="payment.payment_id">
                    <td class="nowrap">#{{ payment.payment_id }}</td>
                    <td>
                      <span class="ref">
                        <span class="nowrap">{{ payment.reference_type }}</span>
                        <span class="muted">{{ payment.reference_id }}</span>
                      </span>
                    </td>
                    <td class="nowrap muted">{{ payment.paid_on }}</td>
                    <td class="num strong">{{ format(payment.amount_minor) }}</td>
                    <td>{{ payment.maker }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section id="jurnal" class="panel" aria-labelledby="jurnal-title">
            <header class="panel-head">
              <h2 id="jurnal-title">Jurnal</h2>
              <span class="count">{{ data.journal.length }} entri</span>
            </header>
            <div v-if="empty" class="panel-empty">
              <h3>Belum ada data</h3>
              <p>Tidak ada jurnal atau audit pada filter ini. Coba periode lain.</p>
            </div>
            <p v-else-if="data.journal.length === 0" class="panel-empty">
              Tidak ada jurnal pada periode ini. Coba periode lain.
            </p>
            <div v-else class="table-wrap">
              <table class="table-primary">
                <thead>
                  <tr>
                    <th scope="col" class="period-cell">Periode</th>
                    <th scope="col">Tanggal</th>
                    <th scope="col">Memo</th>
                    <th scope="col">Baris</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(entry, index) in data.journal" :key="index">
                    <td class="nowrap period-cell">{{ entry.period }}</td>
                    <td class="nowrap muted">{{ entry.date }}</td>
                    <td>{{ entry.memo }}</td>
                    <td>
                      <ul class="lines">
                        <li v-for="(line, lineIndex) in entry.lines" :key="lineIndex">
                          <span class="acct">{{ line.account }}</span>
                          <span class="amt">{{ lineAmount(line) }}</span>
                        </li>
                      </ul>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section id="audit" class="panel" aria-labelledby="audit-title">
            <header class="panel-head">
              <h2 id="audit-title">Audit log</h2>
              <span class="count">{{ data.audit.length }} peristiwa</span>
            </header>
            <p v-if="data.audit.length === 0" class="panel-empty">
              Tidak ada audit pada filter ini. Coba periode lain.
            </p>
            <div v-else class="table-wrap">
              <table class="table-secondary">
                <thead>
                  <tr>
                    <th scope="col">Aktor</th>
                    <th scope="col">Aksi</th>
                    <th scope="col">Request ID</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="event in data.audit" :key="event.request_id">
                    <td class="nowrap">{{ event.who }}</td>
                    <td>{{ event.what }}</td>
                    <td class="mono">{{ event.request_id }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </template>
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
