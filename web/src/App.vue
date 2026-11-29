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
type Dashboard = {
  journal: Entry[];
  audit: AuditEvent[];
  profit_loss: ProfitLoss;
  balance_sheet: BalanceSheet;
};
type Problem = { code: string; message: string; request_id: string };

const TOKEN_KEY = "keuangan.token";
const CLIENTS = ["fin-demo", "crm-kel7", "scm-kel8", "hrm-kel12"];

const token = ref(sessionStorage.getItem(TOKEN_KEY) ?? "");
const clientId = ref("fin-demo");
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
const money = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 0 });
const format = (value: number) => money.format(value);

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
  sessionStorage.removeItem(TOKEN_KEY);
  token.value = "";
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
    token.value = body.access_token;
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
  <main class="shell">
    <header class="masthead">
      <div>
        <p class="eyebrow">PT Panata Jaya Mandiri</p>
        <h1>Keuangan</h1>
      </div>
      <button v-if="token" class="ghost" type="button" @click="logout()">Keluar</button>
    </header>

    <p v-if="problem" class="alert" role="alert">
      <strong>{{ problem.code }}</strong> {{ problem.message }}
      <span class="rid">request_id: {{ problem.request_id }}</span>
    </p>

    <section v-if="!token" class="login" aria-label="Masuk dashboard">
      <h2>Masuk</h2>
      <p class="muted">Token demo per divisi. Secret bawaan <code>demo</code>.</p>
      <form @submit.prevent="login">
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
        <button type="submit" :disabled="loading">{{ loading ? "Memeriksa…" : "Masuk" }}</button>
      </form>
    </section>

    <template v-else>
      <!-- Batas limit sengaja divalidasi server agar envelope error tampil utuh. -->
      <form class="filters" novalidate @submit.prevent="load">
        <label>
          Periode
          <input v-model="period" placeholder="2026-01" inputmode="numeric" />
        </label>
        <label>
          Per tanggal
          <input v-model="asOf" type="date" />
        </label>
        <label>
          Limit audit
          <input v-model.number="limit" type="number" min="1" max="200" />
        </label>
        <button type="submit" :disabled="loading">{{ loading ? "Memuat…" : "Terapkan" }}</button>
      </form>

      <p v-if="loading" class="muted" role="status">Memuat data…</p>

      <template v-else-if="data">
        <section class="cards" aria-label="Ringkasan">
          <article>
            <p class="label">Laba bersih</p>
            <p class="value">{{ format(data.profit_loss.profit_minor) }}</p>
            <p class="hint">periode {{ data.profit_loss.period }}</p>
          </article>
          <article>
            <p class="label">Pendapatan</p>
            <p class="value">{{ format(data.profit_loss.revenue_minor) }}</p>
            <p class="hint">minor IDR</p>
          </article>
          <article>
            <p class="label">Total aset</p>
            <p class="value">{{ format(data.balance_sheet.total_assets_minor) }}</p>
            <p class="hint">per {{ data.balance_sheet.as_of }}</p>
          </article>
          <article>
            <p class="label">Neraca</p>
            <p class="value">{{ data.balance_sheet.balanced ? "Seimbang" : "Tidak seimbang" }}</p>
            <p class="hint">
              ekuitas + liabilitas
              {{ format(data.balance_sheet.total_liabilities_equity_minor) }}
            </p>
          </article>
        </section>

        <section v-if="empty" class="empty">
          <h2>Belum ada data</h2>
          <p class="muted">Tidak ada jurnal atau audit pada filter ini. Coba periode lain.</p>
        </section>

        <div v-else class="panels">
          <section aria-label="Jurnal">
            <h2>Jurnal</h2>
            <p v-if="data.journal.length === 0" class="muted">Tidak ada jurnal pada periode ini.</p>
            <table v-else>
              <thead>
                <tr>
                  <th>Periode</th>
                  <th>Tanggal</th>
                  <th>Memo</th>
                  <th>Baris</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(entry, index) in data.journal" :key="index">
                  <td class="mono">{{ entry.period }}</td>
                  <td class="mono">{{ entry.date }}</td>
                  <td>{{ entry.memo }}</td>
                  <td>
                    <ul class="lines">
                      <li v-for="(line, lineIndex) in entry.lines" :key="lineIndex">
                        <span>{{ line.account }}</span>
                        <span class="mono">{{ format(line.debit) }} / {{ format(line.credit) }}</span>
                      </li>
                    </ul>
                  </td>
                </tr>
              </tbody>
            </table>
          </section>

          <section aria-label="Audit log">
            <h2>Audit log</h2>
            <table>
              <thead>
                <tr>
                  <th>Aktor</th>
                  <th>Aksi</th>
                  <th>Request ID</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="event in data.audit" :key="event.request_id">
                  <td>{{ event.who }}</td>
                  <td>{{ event.what }}</td>
                  <td class="mono">{{ event.request_id }}</td>
                </tr>
              </tbody>
            </table>
          </section>
        </div>
      </template>
    </template>
  </main>
</template>
