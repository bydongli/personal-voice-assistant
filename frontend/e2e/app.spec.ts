import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "SpeechSynthesisUtterance", {
      value: class {
        constructor(public text: string) {}
      },
    });
    Object.defineProperty(window, "speechSynthesis", {
      value: {
        getVoices: () =>
          ["en", "zh", "ja"].map((lang) => ({ lang, localService: true })),
        cancel: () => {},
        speak: (u: any) => {
          (window as any).latest = u;
        },
      },
    });
  });
  await page.request.delete("/api/v1/history");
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
test("native activation pauses and resumes the current sentence", async ({
  page,
}) => {
  await expect(page.locator("h2")).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("daywave-wake")));
  await expect(page.getByLabel("Pause", { exact: true })).toBeVisible();
  await page.evaluate(() => (window as any).latest.onend());
  const sentence = await page.evaluate(() => (window as any).latest.text);
  expect(sentence).toContain("test lab");
  await page.evaluate(() => window.dispatchEvent(new Event("daywave-pause")));
  await page.getByLabel("Play", { exact: true }).click();
  await expect(page.getByLabel("Pause", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => (window as any).latest.text)).toBe(sentence);
});
test("expired credential reconnects once, handles malformed event, releases microphone", async ({
  page,
}) => {
  let boots = 0;
  await page.route("**/api/v1/briefing/latest", async (r) => {
    const res = await r.fetch();
    await r.fulfill({
      response: res,
      json: { ...(await res.json()), live: true },
    });
  });
  await page.route("**/api/v1/session", (r) =>
    r.fulfill({ json: { value: "fake-" + ++boots, seconds: 30 } }),
  );
  await page.route("https://api.openai.com/**", (r) =>
    r.fulfill({
      status: boots === 1 ? 401 : 200,
      body: "fake",
      headers: {
        "access-control-allow-origin": "*",
        "access-control-allow-headers": "*",
      },
    }),
  );
  await page.addInitScript(() => {
    const w = window as any;
    w.stops = 0;
    const tracks = [
      {
        stop() {
          w.stops++;
        },
        enabled: true,
      },
    ];
    Object.defineProperty(navigator, "mediaDevices", {
      value: {
        getUserMedia: async () => ({
          getTracks: () => tracks,
          getAudioTracks: () => tracks,
        }),
      },
    });
    w.RTCPeerConnection = class {
      localDescription = { sdp: "fake" };
      addTrack() {}
      close() {}
      createOffer() {}
      setLocalDescription() {}
      createDataChannel() {
        return (w.channel = { readyState: "open", close() {}, send() {} });
      }
      setRemoteDescription() {
        w.channel.onopen();
      }
    };
  });
  await page.reload();
  await page.getByText("Start voice").click();
  await page.getByText("Allow and connect").click();
  await expect(page.getByRole("status")).toContainText("Listening", {
    timeout: 10000,
  });
  expect(boots).toBe(2);
  await page.evaluate(() => (window as any).channel.onmessage({ data: "bad" }));
  await expect(page.getByRole("status")).toContainText("Invalid");
  await page.getByText("Mute", { exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Muted");
  await page.getByText("End voice").click();
  expect(await page.evaluate(() => (window as any).stops)).toBe(2);
});
test("a late wake response cannot restart a stopped session", async ({
  page,
}) => {
  await expect(page.locator("h2")).toBeVisible();
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/v1/briefing/latest", async (r) => {
    await gate;
    await r.continue();
  });
  const request = page.waitForRequest("**/api/v1/briefing/latest");
  await page.evaluate(() => window.dispatchEvent(new Event("daywave-wake")));
  await request;
  await page.evaluate(() => {
    window.dispatchEvent(new Event("daywave-pause"));
    window.dispatchEvent(new Event("daywave-end"));
  });
  const response = page.waitForResponse("**/api/v1/briefing/latest");
  release();
  await response;
  await expect(page.getByLabel("Play", { exact: true })).toBeVisible();
});
