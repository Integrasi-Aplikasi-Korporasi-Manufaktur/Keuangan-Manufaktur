import type {
  Approval,
  ApprovalList,
  ApprovalStatus,
  CrmOrderItems,
  Dashboard,
  IntegrationKind,
  IntegrationResponse,
  Paged,
  PaymentObligation,
  PaymentRecord,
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
    body: JSON.stringify({ client_id: clientId, client_secret: secret, grant_type: "client_credentials" }),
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

// Barang sales order CRM untuk rincian DP di menu Persetujuan; error mitra ada di body.
export async function fetchCrmOrderItems(token: string, orderNumber: string): Promise<CrmOrderItems> {
  const response = await fetch(`/v1/integration/crm/sales-orders/${encodeURIComponent(orderNumber)}/items`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  await parseOrThrow(response);
  return (await response.json()) as CrmOrderItems;
}

async function send<T>(token: string, path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  await parseOrThrow(response);
  return (await response.json()) as T;
}

export const fetchApprovals = (token: string, status?: ApprovalStatus, limit?: number) => {
  const query = new URLSearchParams();
  if (status) query.set("status", status);
  if (limit) query.set("limit", String(limit));
  const qs = query.toString();
  return send<ApprovalList>(token, `/v1/approvals${qs ? `?${qs}` : ""}`);
};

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

export type PaymentListParams = {
  referenceType?: string;
  referenceId?: string;
  status?: string;
  q?: string;
  sort?: string;
  page?: number;
  perPage?: number;
};

function paymentQuery(params: PaymentListParams): string {
  const query = new URLSearchParams();
  if (params.referenceType && params.referenceType !== "all") query.set("reference_type", params.referenceType);
  if (params.referenceId) query.set("reference_id", params.referenceId);
  if (params.status && params.status !== "all") query.set("status", params.status);
  if (params.q?.trim()) query.set("q", params.q.trim());
  if (params.sort) query.set("sort", params.sort);
  if (params.page) query.set("page", String(params.page));
  if (params.perPage) query.set("per_page", String(params.perPage));
  return query.toString();
}

export const fetchPaymentObligations = (token: string, params: PaymentListParams) =>
  send<Paged<PaymentObligation>>(token, `/v1/payment-obligations?${paymentQuery(params)}`);

export const fetchPayments = (token: string, params: PaymentListParams) =>
  send<Paged<PaymentRecord>>(token, `/v1/payments?${paymentQuery(params)}`);

export const createPayment = (
  token: string,
  body: { reference_type: string; reference_id: string; paid_on: string; amount_minor: number },
  idempotencyKey: string,
) =>
  send<PaymentRecord>(token, "/v1/payments", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(body),
  });
