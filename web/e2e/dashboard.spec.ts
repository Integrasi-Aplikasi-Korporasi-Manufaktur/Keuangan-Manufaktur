import { expect, test } from "@playwright/test";

test("login, kondisi kosong, galat, dan logout", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Secret").fill("demo");
  await page.getByRole("button", { name: "Masuk" }).click();

  await expect(page.getByText("Laba bersih")).toBeVisible();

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
