import { reactive } from "vue";

import { failure, fetchApprovals, fetchDashboard, ProblemError } from "./api";
import type { Dashboard, Problem } from "./types";

const TOKEN_KEY = "keuangan.token";
const CLIENT_KEY = "keuangan.client";

export const session = reactive({
  token: sessionStorage.getItem(TOKEN_KEY) ?? "",
  clientLabel: sessionStorage.getItem(CLIENT_KEY) ?? "fin-demo",
});

export const dashboard = reactive({
  data: null as Dashboard | null,
  loading: false,
  problem: null as Problem | null,
  key: "",
});

let sequence = 0;

export function setSession(token: string, clientLabel: string) {
  session.token = token;
  session.clientLabel = clientLabel;
  sessionStorage.setItem(TOKEN_KEY, token);
  sessionStorage.setItem(CLIENT_KEY, clientLabel);
}

export function clearSession(keepProblem = false) {
  sequence++;
  session.token = "";
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(CLIENT_KEY);
  dashboard.data = null;
  dashboard.loading = false;
  dashboard.key = "";
  if (!keepProblem) dashboard.problem = null;
}

export async function loadDashboard(params: { period?: string; asOf?: string }, force = false) {
  const key = `${params.period ?? ""}|${params.asOf ?? ""}`;
  if (!force && key === dashboard.key && dashboard.data) return;
  const current = ++sequence;
  dashboard.loading = true;
  dashboard.problem = null;
  try {
    const data = await fetchDashboard(session.token, params);
    if (current !== sequence) return;
    dashboard.data = data;
    dashboard.key = key;
  } catch (error) {
    if (current !== sequence) return;
    if (error instanceof ProblemError) {
      dashboard.problem = error.problem;
      if (error.problem.code === "UNAUTHORIZED") clearSession(true);
    } else {
      dashboard.problem = failure("NETWORK_ERROR", "API tidak dapat dijangkau", "");
    }
  } finally {
    if (current === sequence) dashboard.loading = false;
  }
}

// Jumlah permintaan mitra yang menunggu persetujuan, untuk badge menu dan Ringkasan.
export const approvals = reactive({ pending: 0 as number | null });

export async function refreshApprovalCount() {
  if (!session.token) return;
  try {
    const list = await fetchApprovals(session.token, "PENDING");
    approvals.pending = list.counts.PENDING;
  } catch {
    approvals.pending = null;
  }
}
