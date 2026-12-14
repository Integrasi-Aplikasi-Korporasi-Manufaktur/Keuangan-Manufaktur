import { expect, test, type Page } from "@playwright/test";

const dashboard = {
  period: "2026-11",
  as_of: "2026-11-30",
  summary: {
    cash_minor: 2_000_000,
    receivables_minor: 1_500_000,
    payables_minor: 800_000,
    pending_payments_count: 1,
    pending_payments_minor: 500_000,
    budget_remaining_minor: 300_000_000,
    period_status: "OPEN",
  },
  receivables: {
    as_of: "2026-11-30",
    buckets_minor: { "0-30": 1_500_000, "31-60": 0, "61-90": 0, ">90": 0 },
    customers: [
      {
        customer_id: "CUST-001",
        buckets_minor: { "0-30": 1_500_000, "31-60": 0, "61-90": 0, ">90": 0 },
        overdue_minor: 0,
        outstanding_minor: 1_500_000,
      },
    ],
  },
  payables: {
    outstanding_minor: 800_000,
    bills: [
      {
        bill_no: "INV-SUP-001",
        po_code: "PO-001",
        bill_date: "2026-11-10",
        age_days: 20,
        payable_minor: 800_000,
        paid_minor: 0,
        outstanding_minor: 800_000,
        status: "MATCHED",
      },
    ],
  },
  payments: {
    pending: [
      {
        payment_id: 1,
        reference_type: "INVOICE",
        reference_id: "INV-001",
        paid_on: "2026-11-30",
        amount_minor: 500_000,
        maker: "fin-demo",
      },
    ],
    pending_count: 1,
    pending_minor: 500_000,
  },
  budgets: { "WH-01": 300_000_000 },
  budget_periods: [
    {
      cost_center: "WH-01",
      period: "2026-11",
      total_minor: 300_000_000,
      committed_minor: 10_000_000,
      released_minor: 0,
      remaining_minor: 290_000_000,
    },
  ],
  budget_reservations: [
    {
      external_ref: "MR-HRM",
      kind: "SALARY",
      cost_center: "WH-01",
      period: "2026-11",
      amount_minor: 10_000_000,
      status: "APPROVED",
      released_at: null,
      created_at: "2026-11-02T00:00:00+00:00",
    },
  ],
  advances: { outstanding_minor: 0, items: [] },
  credit_notes: { total_minor: 0, items: [] },
  vendor_debit_notes: { total_minor: 0, items: [] },
  production: { costs_minor: 0, orders: [], consumption_minor: 0, consumptions: [] },
  payroll: {
    accruals: [
      {
        run_id: "PAY-2026-11",
        period: "2026-11",
        total_minor: 18_000_000,
        paid_minor: 0,
        status: "POSTED",
        payment_status: "UNPAID",
        gross_minor: 20_000_000,
        pph21_minor: 1_000_000,
        bpjs_minor: 1_000_000,
        paid_pph21_minor: 0,
        paid_bpjs_minor: 0,
      },
    ],
    outstanding_minor: 18_000_000,
  },
  journal: [
    {
      period: "2026-11",
      date: "2026-11-28",
      memo: "Payroll accrual PAY-2026-11",
      lines: [
        { account: "Beban Gaji", debit: 1_000_000, credit: 0 },
        { account: "Beban Gaji", debit: 2_000_000, credit: 0 },
        { account: "Utang Gaji", debit: 0, credit: 3_000_000 },
      ],
    },
    {
      period: "2026-11",
      date: "2026-11-05",
      memo: "Invoice INV-001 untuk CUST-001",
      lines: [
        { account: "Piutang", debit: 1_500_000, credit: 0 },
        { account: "Pendapatan", debit: 0, credit: 1_500_000 },
      ],
    },
  ],
  audit: [
    {
      who: "fin-demo",
      what: "invoice.created",
      before: null,
      after: { invoice_id: "INV-001" },
      request_id: "req-1",
    },
  ],
  profit_loss: {
    period: "2026-11",
    revenue_minor: 1_500_000,
    profit_minor: 1_500_000,
  },
  balance_sheet: {
    as_of: "2026-11-30",
    total_assets_minor: 1_500_000,
    total_liabilities_equity_minor: 1_500_000,
    balanced: true,
  },
};

const emptyDashboard = {
  ...dashboard,
  summary: {
    cash_minor: 0,
    receivables_minor: 0,
    payables_minor: 0,
    pending_payments_count: 0,
    pending_payments_minor: 0,
    budget_remaining_minor: 0,
    period_status: "OPEN",
  },
  receivables: {
    as_of: "2026-11-30",
    buckets_minor: { "0-30": 0, "31-60": 0, "61-90": 0, ">90": 0 },
    customers: [],
  },
  payables: { outstanding_minor: 0, bills: [] },
  payments: { pending: [], pending_count: 0, pending_minor: 0 },
  budgets: {},
  budget_periods: [],
  budget_reservations: [],
  advances: { outstanding_minor: 0, items: [] },
  credit_notes: { total_minor: 0, items: [] },
  vendor_debit_notes: { total_minor: 0, items: [] },
  production: { costs_minor: 0, orders: [], consumption_minor: 0, consumptions: [] },
  payroll: { accruals: [], outstanding_minor: 0 },
  journal: [],
  audit: [],
};

const NAV = [
  "Ringkasan",
  "Persetujuan",
  "Piutang",
  "Pembayaran",
  "Utang vendor",
  "Anggaran & payroll",
  "Jurnal & audit",
  "Integrasi",
];

const approval = {
  approval_id: 7,
  kind: "INVOICE",
  kind_label: "Invoice penjualan",
  target: "CRM",
  status: "PENDING",
  requester: "crm-kel7",
  reference: "SO-1001",
  amount_minor: 11_100_000,
  currency: "IDR",
  submitted_at: "2026-12-09T03:00:00+00:00",
  decided_by: null,
  decided_at: null,
  reason: null,
  result: null,
  request: { sales_order_id: "SO-1001", customer_id: "CUST-01" },
};

async function mockApprovals(page: Page, items: unknown[] = []) {
  await page.route(/\/v1\/approvals/, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items, counts: { PENDING: items.length, APPROVED: 0, REJECTED: 0 } }),
    }),
  );
}

async function mockDashboard(page: Page, payload: unknown = dashboard) {
  await mockApprovals(page);
  await page.route("**/v1/dashboard*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(payload),
    }),
  );
}

async function login(page: Page) {
  await page.goto("/");
  await page.getByLabel("Secret").fill("demo");
  await page.getByRole("button", { name: "Masuk" }).click();
  await expect(page.getByRole("heading", { name: "Laba bersih" })).toBeVisible();
}

async function go(page: Page, name: string) {
  await page.getByRole("link", { name, exact: true }).click();
}

test("login, ringkasan, galat, dan logout", async ({ page }) => {
  await mockDashboard(page);
  await login(page);
  await expect(page.getByText("Pendapatan", { exact: true })).toBeVisible();
  await expect(page.getByText("Total aset")).toBeVisible();
  await expect(page.getByText("Liabilitas + ekuitas")).toBeVisible();
  await expect(page.locator(".badge.balance")).toContainText(/Neraca seimbang|Selisih Rp/);
  await expect(page).toHaveURL(/\/ringkasan$/);

  await page.getByRole("button", { name: "Keluar" }).click();
  await expect(page.getByRole("heading", { name: "Masuk" })).toBeVisible();
  const stored = await page.evaluate(() => sessionStorage.getItem("keuangan.token"));
  expect(stored).toBeNull();
});

test("galat API tampil dengan request_id", async ({ page }) => {
  await page.route("**/v1/dashboard*", (route) =>
    route.fulfill({
      status: 400,
      contentType: "application/json",
      headers: { "X-Request-ID": "req-400" },
      body: JSON.stringify({
        error: { code: "PAYLOAD_INVALID", message: "parameter salah", request_id: "req-400" },
      }),
    }),
  );
  await page.goto("/");
  await page.getByLabel("Secret").fill("demo");
  await page.getByRole("button", { name: "Masuk" }).click();

  const alert = page.getByRole("alert");
  await expect(alert).toContainText("PAYLOAD_INVALID");
  await expect(alert).toContainText("request_id: req-400");
});

test("kondisi kosong menampilkan pesan per halaman", async ({ page }) => {
  await mockDashboard(page, emptyDashboard);
  await login(page);

  await go(page, "Piutang");
  await expect(page.getByText(/Belum ada piutang per tanggal ini/)).toBeVisible();

  await go(page, "Utang vendor");
  await expect(page.getByText(/Belum ada utang vendor/)).toBeVisible();

  await go(page, "Ringkasan");
  await expect(page.getByText(/Tidak ada yang perlu ditindaklanjuti/)).toBeVisible();
});

test("token tidak valid kembali ke login dengan request_id", async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem("keuangan.token", "bukan-token"));
  await page.goto("/");

  const alert = page.getByRole("alert");
  await expect(alert).toContainText("UNAUTHORIZED");
  await expect(alert).toContainText("request_id:");
  await expect(page.getByRole("heading", { name: "Masuk" })).toBeVisible();
  const stored = await page.evaluate(() => sessionStorage.getItem("keuangan.token"));
  expect(stored).toBeNull();
});

test("secret salah menampilkan kode dan request_id", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Secret").fill("salah");
  await page.getByRole("button", { name: "Masuk" }).click();

  const alert = page.getByRole("alert");
  await expect(alert).toContainText("UNAUTHORIZED");
  await expect(alert).toContainText("request_id:");
  await expect(page.getByRole("heading", { name: "Masuk" })).toBeVisible();
});

test("foto login dikirim sebagai WebP dan dashboard tanpa band foto", async ({ page }) => {
  await page.goto("/");
  const parts = page.locator(".login-visual img");
  await expect(parts).toBeVisible();
  const partsSrc = await parts.getAttribute("src");
  expect(partsSrc).toMatch(/\.webp$/);
  const partsResponse = await page.request.get(new URL(partsSrc!, page.url()).href);
  expect(partsResponse.headers()["content-type"]).toContain("image/webp");
  expect(await parts.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);

  await mockDashboard(page);
  await login(page);
  await expect(page.locator(".band-photo")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1, name: "Ringkasan" })).toBeVisible();
});

test("jurnal dan audit merender data API", async ({ page }) => {
  await mockDashboard(page);
  await login(page);

  await go(page, "Jurnal & audit");
  await expect(page.getByRole("heading", { level: 2, name: "Jurnal" })).toBeVisible();
  await expect(page.getByText("2 entri")).toBeVisible();

  const payroll = page.locator(".journal-entry", { hasText: "Akrual gaji" });
  await expect(payroll.getByText("Beban Gaji")).toBeVisible();
  await expect(payroll.locator(".mult")).toContainText("2 baris");
  await expect(payroll.getByText("Rp 3.000.000")).toBeVisible();
  await expect(payroll.getByText("Utang Gaji")).toBeVisible();

  const invoice = page.locator(".journal-entry", { hasText: "Penerbitan faktur penjualan" });
  await expect(invoice.getByText("INV-001 · CUST-001")).toBeVisible();
  await expect(invoice.getByText("Piutang")).toBeVisible();
  await expect(invoice.getByText("Pendapatan")).toBeVisible();
  await expect(invoice.getByText("Rp 1.500.000")).toBeVisible();
  await expect(invoice.getByText("2026-11-05")).toBeVisible();

  await page.getByRole("link", { name: /^Audit log/ }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Audit log" })).toBeVisible();
  await expect(page.getByText("1 peristiwa")).toBeVisible();
  for (const name of ["Aktor", "Aksi", "Request ID"]) {
    await expect(page.getByRole("columnheader", { name })).toBeVisible();
  }
  await expect(page.getByText("invoice.created")).toBeVisible();
  await expect(page.getByText("req-1")).toBeVisible();
});

test("tabel 20 baris dan pager next/prev", async ({ page }) => {
  await mockDashboard(page, {
    ...dashboard,
    audit: Array.from({ length: 25 }, (_, index) => ({
      who: "fin-demo",
      what: `event-${index + 1}`,
      before: null,
      after: null,
      request_id: `req-${index + 1}`,
    })),
  });
  await login(page);
  await go(page, "Jurnal & audit");
  await page.getByRole("link", { name: /^Audit log/ }).click();

  await expect(page.getByText("Menampilkan 1–20 dari 25")).toBeVisible();
  await expect(page.getByText("event-1", { exact: true })).toBeVisible();
  await expect(page.getByText("event-21", { exact: true })).toBeHidden();

  await page.getByRole("button", { name: "Berikutnya" }).click();
  await expect(page.getByText("Menampilkan 21–25 dari 25")).toBeVisible();
  await expect(page.getByText("event-21", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Sebelumnya" }).click();
  await expect(page.getByText("Menampilkan 1–20 dari 25")).toBeVisible();
});

test("piutang, utang, pembayaran, anggaran, dan payroll merender data API", async ({ page }) => {
  await mockDashboard(page);
  await login(page);

  await go(page, "Piutang");
  await expect(page.getByRole("heading", { level: 2, name: "Piutang per pelanggan" })).toBeVisible();
  await expect(page.getByText("CUST-001")).toBeVisible();
  await expect(page.getByText("1.500.000").first()).toBeVisible();

  await go(page, "Utang vendor");
  await expect(page.getByRole("heading", { level: 2, name: "Tagihan vendor" })).toBeVisible();
  await expect(page.getByText("INV-SUP-001")).toBeVisible();
  await expect(page.getByText("PO-001")).toBeVisible();
  await expect(page.getByText("Cocok 3 arah")).toBeVisible();
  await expect(page.locator("#utang-title + .panel-sub").getByRole("link", { name: "Pembayaran" })).toBeVisible();

  await go(page, "Anggaran & payroll");
  await expect(page.getByRole("heading", { level: 2, name: "Anggaran per cost center dan periode" })).toBeVisible();
  await expect(page.getByText("WH-01").first()).toBeVisible();
  await expect(page.getByText("Periode 2026-11").first()).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Reservasi anggaran" })).toBeVisible();
  await expect(page.getByText("MR-HRM")).toBeVisible();
  await expect(page.getByText("Gaji HRM · WH-01")).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Payroll" })).toBeVisible();
  await expect(page.getByText("PAY-2026-11")).toBeVisible();
  await expect(page.getByText("PPh 21 + BPJS")).toBeVisible();
});

test("neraca tidak seimbang menampilkan selisih", async ({ page }) => {
  await mockDashboard(page, {
    ...dashboard,
    balance_sheet: {
      ...dashboard.balance_sheet,
      total_liabilities_equity_minor: 1_400_000,
      balanced: false,
    },
  });
  await login(page);
  await expect(page.locator(".badge.balance")).toContainText("Selisih Rp 100.000");
  await expect(page.getByText("Neraca tidak seimbang, periksa jurnal")).toBeVisible();
});

test("state memuat tampil saat data lambat", async ({ page }) => {
  await page.route("**/v1/dashboard*", async (route) => {
    const { promise, resolve } = Promise.withResolvers<void>();
    setTimeout(resolve, 500);
    await promise;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(dashboard),
    });
  });
  await page.goto("/");
  await page.getByLabel("Secret").fill("demo");
  await page.getByRole("button", { name: "Masuk" }).click();
  await expect(page.getByRole("status")).toContainText("Memuat data");
  await expect(page.getByRole("heading", { name: "Laba bersih" })).toBeVisible();
});

test("filter per halaman mengirim period dan as_of", async ({ page }) => {
  await mockDashboard(page);
  await login(page);

  await go(page, "Jurnal & audit");
  const periodRequest = page.waitForRequest(
    (request) =>
      request.url().includes("/v1/dashboard?") && request.url().includes("period=2026-10"),
  );
  await page.getByLabel("Periode").fill("2026-10");
  await page.getByRole("button", { name: "Terapkan" }).click();
  await periodRequest;
  await expect(page).toHaveURL(/period=2026-10/);

  await go(page, "Piutang");
  const dateRequest = page.waitForRequest(
    (request) =>
      request.url().includes("/v1/dashboard?") && request.url().includes("as_of=2026-10-31"),
  );
  await page.getByLabel("Per tanggal").fill("2026-10-31");
  await page.getByRole("button", { name: "Terapkan" }).click();
  await dateRequest;
});

test("integrasi: satu halaman, status tiap mitra, dan error per section", async ({ page }) => {
  const offline = { ok: false, error: { code: "PARTNER_UNREACHABLE", message: "tidak dapat dijangkau" } };
  await page.route("**/v1/integration/crm", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        source: "CRM",
        fetched_at: "2026-12-09T03:00:00+00:00",
        sections: {
          customers: {
            ok: true,
            count: 1,
            items: [{ code: "CUST-001", name: "PT Uji", customer_type: "B2B", credit_limit_minor: 1_000_000, is_active: true }],
          },
          sales_orders: {
            ok: false,
            error: { code: "PARTNER_UNREACHABLE", message: "CRM tidak dapat dijangkau" },
          },
          complaints: { ok: true, count: 0, items: [] },
        },
      }),
    }),
  );
  await page.route("**/v1/integration/hrm", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        source: "HRM",
        fetched_at: "2026-12-09T03:00:00+00:00",
        sections: { employees: offline, manpower: offline },
      }),
    }),
  );
  await page.route("**/v1/integration/scm", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        source: "SCM",
        fetched_at: "2026-12-09T03:00:00+00:00",
        sections: {
          products: offline,
          purchase_orders: { ok: true, count: 0, items: [] },
          goods_receipts: { ok: true, count: 0, items: [] },
          vendor_bills: { ok: true, count: 0, items: [] },
        },
      }),
    }),
  );
  await mockDashboard(page);
  await login(page);
  await go(page, "Integrasi");

  const cards = page.locator(".partner-card");
  await expect(cards.filter({ hasText: "CRM" })).toContainText("Terhubung");
  await expect(cards.filter({ hasText: "HRM" })).toContainText("Tidak terhubung");
  await expect(page.getByRole("heading", { level: 2, name: "Pelanggan" })).toBeVisible();
  await expect(page.getByText("PT Uji")).toBeVisible();
  await expect(page.getByText("CRM tidak dapat dijangkau")).toBeVisible();
  await expect(page.getByText("Tidak ada data.")).toBeVisible();

  await cards.filter({ hasText: "SCM" }).click();
  await expect(page).toHaveURL(/\/integrasi\/scm$/);
  await expect(page.getByRole("heading", { level: 2, name: "SCM belum terhubung" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Tagihan vendor" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Produk" })).toHaveCount(0);
});

test("persetujuan: setujui permintaan mitra dan tolak dengan alasan", async ({ page }) => {
  await mockDashboard(page);
  let items: unknown[] = [approval, { ...approval, approval_id: 8, reference: "SO-1002" }];
  await page.unroute(/\/v1\/approvals/);
  await page.route(/\/v1\/approvals/, async (route) => {
    const url = route.request().url();
    if (url.endsWith("/approve")) {
      items = items.filter((item) => (item as { approval_id: number }).approval_id !== 7);
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...approval, status: "APPROVED" }) });
    }
    if (url.endsWith("/reject")) {
      expect(route.request().postDataJSON()).toEqual({ reason: "Harga tidak sesuai" });
      items = [];
      return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...approval, status: "REJECTED" }) });
    }
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items, counts: { PENDING: items.length, APPROVED: 0, REJECTED: 0 } }),
    });
  });
  await login(page);
  await expect(page.locator(".nav-badge")).toHaveText("2");
  await page.getByRole("link", { name: /^Persetujuan/ }).click();

  const first = page.locator("li.request", { hasText: "SO-1001" });
  await expect(first).toContainText("Invoice penjualan");
  await expect(first).toContainText("Rp 11.100.000");
  await first.getByRole("button", { name: "Setujui" }).click();
  await expect(page.getByRole("status").filter({ hasText: "disetujui dan diposting" })).toBeVisible();
  await expect(page.locator(".nav-badge")).toHaveText("1");

  const second = page.locator("li.request", { hasText: "SO-1002" });
  await second.getByRole("button", { name: "Tolak" }).click();
  await second.getByLabel("Alasan penolakan").fill("Harga tidak sesuai");
  await second.getByRole("button", { name: "Kirim penolakan" }).click();
  await expect(page.getByText(/Tidak ada permintaan yang menunggu/)).toBeVisible();
  await expect(page.locator(".nav-badge")).toHaveCount(0);

  // Pembayaran buatan akun yang sedang masuk tidak bisa disetujui sendiri.
  await expect(page.getByText("Dibuat akun ini, tidak bisa disetujui sendiri")).toBeVisible();
});

test("layout ponsel tanpa overflow dan kontrol tetap terjangkau", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockDashboard(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Masuk" })).toBeVisible();
  const loginOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(loginOverflow).toBeLessThanOrEqual(0);

  await page.getByLabel("Secret").fill("demo");
  await page.getByRole("button", { name: "Masuk" }).click();
  await expect(page.getByRole("heading", { name: "Laba bersih" })).toBeVisible();

  for (const name of NAV) {
    await expect(page.getByRole("link", { name, exact: true })).toBeVisible();
  }
  await expect(page.getByRole("button", { name: "Keluar" })).toBeVisible();

  await go(page, "Jurnal & audit");
  await expect(page.getByRole("heading", { level: 3, name: "Penerbitan faktur penjualan" })).toBeVisible();
  await expect(page.getByText("INV-001 · CUST-001")).toBeVisible();

  for (const name of ["Ringkasan", "Piutang", "Jurnal & audit"]) {
    const box = await page.getByRole("link", { name, exact: true }).boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
  }
  const logoutBox = await page.getByRole("button", { name: "Keluar" }).boundingBox();
  expect(logoutBox?.height ?? 0).toBeGreaterThanOrEqual(44);
  const periodBox = await page.getByLabel("Periode").boundingBox();
  expect(periodBox?.height ?? 0).toBeGreaterThanOrEqual(44);

  const dashboardOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(dashboardOverflow).toBeLessThanOrEqual(0);
});

test("keyboard mencapai navigasi dan fokus terlihat", async ({ page }) => {
  await mockDashboard(page);
  await login(page);
  await page.keyboard.press("Tab");

  const focus = await page.evaluate(() => {
    const element = document.activeElement as HTMLElement;
    const style = getComputedStyle(element);
    return {
      text: element.textContent?.trim() ?? "",
      outlineStyle: style.outlineStyle,
      outlineWidth: style.outlineWidth,
    };
  });
  expect(focus.text).toBe("Ringkasan");
  expect(focus.outlineStyle).toBe("solid");
  expect(focus.outlineWidth).toBe("2px");

  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/ringkasan$/);
});

test("prefers-reduced-motion mematikan transisi", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Masuk" })).toBeVisible();

  const duration = await page
    .locator(".btn")
    .first()
    .evaluate((element) => getComputedStyle(element).transitionDuration);
  const behavior = await page.evaluate(() => getComputedStyle(document.documentElement).scrollBehavior);
  expect(duration).toBe("0s");
  expect(behavior).toBe("auto");
});

test("pembayaran: fin-demo mencatat kewajiban yang dipilih dan riwayat tampil", async ({ page }) => {
  await mockDashboard(page);
  let postedBody: Record<string, unknown> | null = null;
  let postedKey = "";
  const created = {
    payment_id: 10,
    reference_type: "INVOICE",
    reference_id: "INV-001",
    paid_on: "2026-12-14",
    currency: "IDR",
    amount_minor: 85_000_000_000,
    status: "PENDING",
    maker: "fin-demo",
    checker: null,
    first_checker: null,
    first_approved_at: null,
    approved_at: null,
    journal_entry_id: null,
    created_at: "2026-12-14T10:00:00+00:00",
  };
  await page.route("**/v1/payment-obligations*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            reference_type: "INVOICE",
            reference_id: "INV-001",
            customer_id: "CUST-001",
            po_code: null,
            period: null,
            due_date: "2026-12-19",
            bill_date: null,
            outstanding_minor: 85_000_000_000,
            currency: "IDR",
            source_status: "ISSUED",
            pending_payment: null,
            available_for_recording: true,
          },
        ],
        total: 1,
        page: 1,
        per_page: 20,
      }),
    }),
  );
  await page.route("**/v1/payments*", async (route) => {
    const request = route.request();
    if (request.method() === "POST") {
      postedBody = request.postDataJSON() as Record<string, unknown>;
      postedKey = request.headers()["idempotency-key"] ?? "";
      return route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify(created),
      });
    }
    const url = new URL(request.url());
    if (url.searchParams.has("reference_id")) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [], total: 0, page: 1, per_page: 1 }),
      });
    }
    const paid = {
      ...created,
      payment_id: 9,
      amount_minor: 1_000_000,
      status: "PAID",
      checker: "fin-checker",
      approved_at: "2026-12-14T09:00:00+00:00",
      journal_entry_id: 99,
    };
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: postedBody ? [created, paid] : [paid],
        total: postedBody ? 2 : 1,
        page: 1,
        per_page: 20,
      }),
    });
  });

  await login(page);
  await go(page, "Pembayaran");
  await expect(page.getByRole("heading", { level: 2, name: "Daftar kewajiban" })).toBeVisible();
  await expect(page.getByRole("button", { name: "INV-001" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Riwayat pencatatan" })).toBeVisible();
  await expect(page.getByText("fin-checker")).toBeVisible();

  await page.getByRole("button", { name: "INV-001" }).click();
  await expect(page.getByRole("button", { name: "Catat pembayaran" })).toBeEnabled();
  await page.getByRole("button", { name: "Catat pembayaran" }).click();

  await expect(page.getByText(/Pembayaran #10 untuk INV-001 dicatat/)).toBeVisible();
  expect(postedBody).toMatchObject({
    reference_type: "INVOICE",
    reference_id: "INV-001",
    amount_minor: 85_000_000_000,
  });
  expect(postedKey).toBe("payment:INVOICE:INV-001:1");
  await expect(page.getByRole("cell", { name: "#10" })).toBeVisible();
});
