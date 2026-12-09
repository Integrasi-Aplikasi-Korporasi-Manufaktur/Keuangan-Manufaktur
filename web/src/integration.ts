import { onMounted, ref } from "vue";

import { fetchIntegration, ProblemError } from "./api";
import { clearSession, session } from "./store";
import type { IntegrationKind, IntegrationResponse, Problem } from "./types";

export function useIntegration(kind: IntegrationKind) {
  const data = ref<IntegrationResponse | null>(null);
  const loading = ref(false);
  const problem = ref<Problem | null>(null);

  async function load() {
    loading.value = true;
    problem.value = null;
    try {
      data.value = await fetchIntegration(session.token, kind);
    } catch (error) {
      if (error instanceof ProblemError) {
        problem.value = error.problem;
        if (error.problem.code === "UNAUTHORIZED") clearSession();
      } else {
        problem.value = { code: "NETWORK_ERROR", message: "API tidak dapat dijangkau", request_id: "-" };
      }
    } finally {
      loading.value = false;
    }
  }

  onMounted(load);
  return { data, loading, problem, load };
}
