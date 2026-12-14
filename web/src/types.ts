export type Line = { account: string; debit: number; credit: number };
export type Entry = { period: string; date: string; memo: string; lines: Line[] };
export type AuditEvent = {
  who: string;
  what: string;
  before: unknown;
  after: unknown;
  request_id: string;
};
export type ProfitLoss = { period: string; revenue_minor: number; profit_minor: number };
export type BalanceSheet = {
  as_of: string;
  total_assets_minor: number;
  total_liabilities_equity_minor: number;
  balanced: boolean;
};
export type Summary = {
  cash_minor: number;
  receivables_minor: number;
  payables_minor: number;
  pending_payments_count: number;
  pending_payments_minor: number;
  budget_remaining_minor: number;
  period_status: string;
};
export type ReceivableCustomer = {
  customer_id: string;
  buckets_minor: Record<string, number>;
  overdue_minor: number;
  outstanding_minor: number;
};
export type Receivables = {
  as_of: string;
  buckets_minor: Record<string, number>;
  customers: ReceivableCustomer[];
};
export type Bill = {
  bill_no: string;
  po_code: string;
  bill_date: string;
  age_days: number;
  payable_minor: number;
  paid_minor: number;
  outstanding_minor: number;
  status: string;
};
export type PendingPayment = {
  payment_id: number;
  reference_type: string;
  reference_id: string;
  paid_on: string;
  amount_minor: number;
  maker: string;
  first_checker: string | null;
};
export type PendingPaymentSummary = {
  payment_id: number;
  paid_on: string;
  amount_minor: number;
  maker: string;
  first_checker: string | null;
};
export type PaymentObligation = {
  reference_type: string;
  reference_id: string;
  customer_id: string | null;
  po_code: string | null;
  period: string | null;
  due_date: string | null;
  bill_date: string | null;
  outstanding_minor: number;
  currency: string;
  source_status: string;
  pending_payment: PendingPaymentSummary | null;
  available_for_recording: boolean;
};
export type PaymentRecord = {
  payment_id: number;
  reference_type: string;
  reference_id: string;
  paid_on: string;
  currency: string;
  amount_minor: number;
  status: string;
  maker: string;
  checker: string | null;
  first_checker: string | null;
  first_approved_at: string | null;
  approved_at: string | null;
  journal_entry_id: number | null;
  created_at: string | null;
};
export type Paged<T> = { items: T[]; total: number; page: number; per_page: number };
export type PayrollAccrual = {
  run_id: string;
  period: string;
  total_minor: number;
  paid_minor: number;
  status: string;
  payment_status: string;
  gross_minor: number;
  pph21_minor: number;
  bpjs_minor: number;
  paid_pph21_minor: number;
  paid_bpjs_minor: number;
};
export type BudgetPeriod = {
  cost_center: string;
  period: string;
  total_minor: number;
  committed_minor: number;
  released_minor: number;
  remaining_minor: number;
};
export type BudgetReservation = {
  external_ref: string;
  kind: string;
  cost_center: string;
  period: string;
  amount_minor: number;
  status: string;
  released_at: string | null;
  created_at: string;
};
export type CustomerAdvance = {
  sales_order_id: string;
  customer_id: string;
  received_on: string;
  amount_minor: number;
  remaining_minor: number;
  status: string;
};
export type CreditNote = {
  complaint_id: string;
  total_minor: number;
  created_at: string;
};
export type VendorDebitNote = {
  debit_note_no: string;
  complaint_id: string;
  supplier_code: string;
  amount_minor: number;
  issued_on: string;
};
export type ProductionOrder = {
  order_code: string;
  amount_minor: number;
  recorded_on: string;
};
export type MaterialConsumption = {
  consumption_id: string;
  po_code: string;
  amount_minor: number;
  payable_minor: number;
  consumption_date: string;
};
export type Dashboard = {
  period: string;
  as_of: string;
  summary: Summary;
  receivables: Receivables;
  payables: { outstanding_minor: number; bills: Bill[] };
  payments: { pending: PendingPayment[]; pending_count: number; pending_minor: number };
  budgets: Record<string, number>;
  budget_periods: BudgetPeriod[];
  budget_reservations: BudgetReservation[];
  advances: { outstanding_minor: number; items: CustomerAdvance[] };
  credit_notes: { total_minor: number; items: CreditNote[] };
  vendor_debit_notes: { total_minor: number; items: VendorDebitNote[] };
  production: {
    costs_minor: number;
    orders: ProductionOrder[];
    consumption_minor: number;
    consumptions: MaterialConsumption[];
  };
  payroll: { accruals: PayrollAccrual[]; outstanding_minor: number };
  journal: Entry[];
  audit: AuditEvent[];
  profit_loss: ProfitLoss;
  balance_sheet: BalanceSheet;
};

export type Problem = { code: string; message: string; request_id: string };

export type IntegrationRow = Record<string, unknown>;
export type IntegrationSection = {
  ok: boolean;
  count?: number;
  items?: IntegrationRow[];
  error?: { code: string; message: string; status?: number };
};
export type IntegrationResponse = {
  source: string;
  fetched_at: string;
  sections: Record<string, IntegrationSection>;
};
export type IntegrationKind = "crm" | "hrm" | "scm";

export type Column = {
  key: string;
  label: string;
  money?: boolean;
  numeric?: boolean;
  nowrap?: boolean;
  datetime?: boolean;
};

export type ApprovalStatus = "PENDING" | "APPROVED" | "REJECTED";
export type Approval = {
  approval_id: number;
  kind: string;
  kind_label: string;
  target: "CRM" | "HRM" | "SCM" | null;
  status: ApprovalStatus;
  requester: string;
  reference: string;
  amount_minor: number | null;
  currency: string;
  submitted_at: string;
  decided_by: string | null;
  decided_at: string | null;
  reason: string | null;
  result: Record<string, unknown> | null;
  request?: Record<string, unknown>;
};
export type ApprovalList = { items: Approval[]; counts: Record<ApprovalStatus, number> };

export type CrmOrderItem = {
  product_id: string | null;
  product_name: string | null;
  quantity: number | null;
  unit_price_minor: number | null;
  discount_percent: number | null;
  line_total_minor: number | null;
};

export type CrmOrderItems =
  | { ok: true; order_number: string; count: number; items: CrmOrderItem[] }
  | { ok: false; error: { code: string; message: string; status?: number } };
