import { expect, test, type Page } from "@playwright/test";

const dashboard = {
  journal: [
    {
      period: "2026-11",
      date: "2026-11-05",
      memo: "Invoice penjualan INV-001",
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

async function mockDashboard(page: Page, payload: unknown = dashboard) {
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

test("login, ringkasan, kondisi kosong, galat, dan logout", async ({ page }) => {
  await login(page);
  await expect(page.getByText("Pendapatan")).toBeVisible();
  await expect(page.getByText("Total aset")).toBeVisible();
  await expect(page.getByText("Liabilitas + ekuitas")).toBeVisible();
  await expect(page.locator(".badge")).toContainText(/Neraca seimbang|Selisih Rp/);

  await page.getByLabel("Periode").fill("1999-01");
  await page.getByRole("button", { name: "Terapkan" }).click();
  await expect(page.getByRole("heading", { name: "Belum ada data" })).toBeVisible();

  await page.getByLabel("Limit audit").fill("999");
  await page.getByRole("button", { name: "Terapkan" }).click();
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("PAYLOAD_INVALID");
  await expect(alert).toContainText("request_id:");

  await page.getByRole("button", { name: "Keluar" }).click();
  await expect(page.getByRole("heading", { name: "Masuk" })).toBeVisible();
  const stored = await page.evaluate(() => sessionStorage.getItem("keuangan.token"));
  expect(stored).toBeNull();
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

test("foto login dan band dikirim sebagai WebP", async ({ page }) => {
  await page.goto("/");
  const parts = page.locator(".login-visual img");
  await expect(parts).toBeVisible();
  const partsSrc = await parts.getAttribute("src");
  expect(partsSrc).toMatch(/\.webp$/);
  const partsResponse = await page.request.get(new URL(partsSrc!, page.url()).href);
  expect(partsResponse.headers()["content-type"]).toContain("image/webp");
  expect(await parts.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);

  await login(page);
  const band = page.locator(".band-photo");
  const bandSrc = await band.getAttribute("src");
  expect(bandSrc).toMatch(/\.webp$/);
  const bandResponse = await page.request.get(new URL(bandSrc!, page.url()).href);
  expect(bandResponse.headers()["content-type"]).toContain("image/webp");
  expect(await band.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
});

test("jurnal dan audit merender data API", async ({ page }) => {
  await mockDashboard(page);
  await login(page);

  await expect(page.getByRole("heading", { name: "Jurnal" })).toBeVisible();
  await expect(page.getByText("1 entri")).toBeVisible();
  for (const name of ["Periode", "Tanggal", "Memo", "Baris"]) {
    await expect(page.getByRole("columnheader", { name })).toBeVisible();
  }
  await expect(page.getByText("2026-11-05")).toBeVisible();
  await expect(page.getByText("Piutang")).toBeVisible();
  await expect(page.getByText("D 1.500.000")).toBeVisible();
  await expect(page.locator("#jurnal").getByText("Pendapatan")).toBeVisible();
  await expect(page.getByText("K 1.500.000")).toBeVisible();

  await expect(page.getByRole("heading", { name: "Audit log" })).toBeVisible();
  await expect(page.getByText("1 peristiwa")).toBeVisible();
  for (const name of ["Aktor", "Aksi", "Request ID"]) {
    await expect(page.getByRole("columnheader", { name })).toBeVisible();
  }
  await expect(page.getByText("invoice.created")).toBeVisible();
  await expect(page.getByText("req-1")).toBeVisible();
  await expect(page.locator(".figure")).toContainText("1.500.000");
  await expect(page.locator(".badge")).toContainText("Neraca seimbang");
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
  await expect(page.locator(".badge")).toContainText("Selisih Rp 100.000");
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

test("filter mengirim period, as_of, dan limit", async ({ page }) => {
  await mockDashboard(page);
  await login(page);
  const requested = page.waitForRequest(
    (request) =>
      request.url().includes("/v1/dashboard?") &&
      request.url().includes("period=2026-10") &&
      request.url().includes("as_of=2026-10-31") &&
      request.url().includes("limit=10"),
  );

  await page.getByLabel("Periode").fill("2026-10");
  await page.getByLabel("Per tanggal").fill("2026-10-31");
  await page.getByLabel("Limit audit").fill("10");
  await page.getByRole("button", { name: "Terapkan" }).click();
  await requested;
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
  await expect(page.getByRole("link", { name: "Ringkasan" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Jurnal" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Audit log" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Keluar" })).toBeVisible();
  await expect(page.getByText("Piutang")).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Periode" })).toBeHidden();
  await expect(page.getByText("D 1.500.000")).toBeVisible();

  for (const name of ["Ringkasan", "Jurnal", "Audit log"]) {
    const box = await page.getByRole("link", { name }).boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
  }
  for (const name of ["Keluar"]) {
    const box = await page.getByRole("button", { name }).boundingBox();
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
  }
  const periodBox = await page.getByLabel("Periode").boundingBox();
  expect(periodBox?.height ?? 0).toBeGreaterThanOrEqual(44);

  const dashboardOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(dashboardOverflow).toBeLessThanOrEqual(0);
});

test("keyboard mencapai navigasi dan fokus terlihat", async ({ page }) => {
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
  await expect(page).toHaveURL(/#ringkasan$/);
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
