import { onMounted, reactive } from "vue";

import { fetchIntegration, ProblemError } from "./api";
import { clearSession, session } from "./store";
import type { IntegrationKind, IntegrationResponse, Problem } from "./types";

type PartnerState = { data: IntegrationResponse | null; loading: boolean; problem: Problem | null };

// Ketiga mitra dimuat bersamaan agar status koneksi tampil di satu layar.
export function useIntegrations(kinds: IntegrationKind[]) {
  const state = reactive(
    Object.fromEntries(kinds.map((kind) => [kind, { data: null, loading: false, problem: null }])),
  ) as Record<IntegrationKind, PartnerState>;

  async function load(kind: IntegrationKind) {
    const partner = state[kind];
    partner.loading = true;
    partner.problem = null;
    try {
      partner.data = await fetchIntegration(session.token, kind);
    } catch (error) {
      if (error instanceof ProblemError) {
        partner.problem = error.problem;
        if (error.problem.code === "UNAUTHORIZED") clearSession();
      } else {
        partner.problem = { code: "NETWORK_ERROR", message: "API tidak dapat dijangkau", request_id: "-" };
      }
    } finally {
      partner.loading = false;
    }
  }

  const loadAll = () => Promise.all(kinds.map(load));
  onMounted(loadAll);
  return { state, load, loadAll };
}
