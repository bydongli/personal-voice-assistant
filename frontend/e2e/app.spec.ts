import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "speechSynthesis", {
      value: { getVoices: () => [], cancel: () => {}, speak: () => {} },
    });
  });
  await page.goto("/");
});
test("tablet dashboard, multilingual controls and restart", async ({
  page,
}) => {
  await expect(page.getByText("Fictional demo")).toBeVisible();
  await page.screenshot({ path: "../data/tablet.png", fullPage: true });
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Play");
  await click("Next");
  await click("Pause");
  await page.getByLabel("Language").selectOption("zh");
  await expect(page.locator("h2")).toContainText("离线支付");
  await page.getByLabel("Ask a question").fill("Why does it matter?");
  await click("Send");
  await expect(page.locator(".chat p")).toContainText("outages");
  await page.reload();
  await expect(page.locator("h2")).toContainText("离线支付");
  await click("Play");
  await click("Stop");
  await click("Previous");
  await click("Pause");
});
test("microphone denial and offline controls", async ({ page }) => {
  await page.evaluate(() =>
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia: () => Promise.reject(new DOMException("denied")) },
    }),
  );
  await page.getByText("Start voice").click();
  await page.getByText("Test microphone", { exact: true }).click();
  await expect(page.getByRole("status")).toContainText("unavailable");
  await page.route("**/api/v1/tool", (r) => r.abort());
  await page.getByLabel("Next", { exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Offline");
  await expect(page.locator("h2")).toContainText("SoraPay");
});
test("mobile layout and settings", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 820 });
  await page.getByLabel("Settings", { exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("Offline fixtures");
  expect(await page.evaluate(() => document.body.scrollWidth)).toBe(375);
});
