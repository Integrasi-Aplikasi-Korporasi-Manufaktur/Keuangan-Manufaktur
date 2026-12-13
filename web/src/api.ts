import type {
  Approval,
  ApprovalList,
  ApprovalStatus,
  Dashboard,
  IntegrationKind,
  IntegrationResponse,
  PendingPayment,
  Problem,
} from "./types";

export class ProblemError extends Error {
  constructor(readonly problem: Problem) {
    super(problem.message);
  }
}

export function failure(code: string, message: string, requestId: string): Problem {
  return { code, message, request_id: requestId || "-" };
}

export async function parseProblem(response: Response): Promise<Problem> {
  const requestId = response.headers.get("X-Request-ID") ?? "";
  const body = (await response.json().catch(() => null)) as { error?: Problem } | null;
  if (body?.error) return body.error;
  return failure("HTTP_ERROR", `HTTP ${response.status}`, requestId);
}

async function parseOrThrow(response: Response): Promise<void> {
  if (response.ok) return;
  throw new ProblemError(await parseProblem(response));
}

export async function requestToken(clientId: string, secret: string): Promise<string> {
  const response = await fetch("/oauth/token", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_id: clientId, client_secret: secret }),
  });
  await parseOrThrow(response);
  const body = (await response.json()) as { access_token: string };
  return body.access_token;
}

export async function fetchDashboard(
  token: string,
  params: { period?: string; asOf?: string },
): Promise<Dashboard> {
  const query = new URLSearchParams();
  if (params.period) query.set("period", params.period);
  if (params.asOf) query.set("as_of", params.asOf);
  const response = await fetch(`/v1/dashboard?${query}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  await parseOrThrow(response);
  return (await response.json()) as Dashboard;
}

export async function fetchIntegration(
  token: string,
  kind: IntegrationKind,
): Promise<IntegrationResponse> {
  const response = await fetch(`/v1/integration/${kind}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  await parseOrThrow(response);
  return (await response.json()) as IntegrationResponse;
}

async function send<T>(token: string, path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  await parseOrThrow(response);
  return (await response.json()) as T;
}

export const fetchApprovals = (token: string, status?: ApprovalStatus) =>
  send<ApprovalList>(token, `/v1/approvals${status ? `?status=${status}` : ""}`);

export const approveRequest = (token: string, id: number) =>
  send<Approval>(token, `/v1/approvals/${id}/approve`, { method: "POST" });

export const rejectRequest = (token: string, id: number, reason: string) =>
  send<Approval>(token, `/v1/approvals/${id}/reject`, { method: "POST", body: JSON.stringify({ reason }) });

export const approvePayment = (token: string, payment: PendingPayment) =>
  send<Record<string, unknown>>(token, `/v1/payments/${payment.payment_id}/approve`, {
    method: "POST",
    headers: {
      "Idempotency-Key": payment.first_checker
        ? `payment-approve:${payment.payment_id}:2`
        : `payment-approve:${payment.payment_id}`,
    },
  });
