import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { loginAs } from "./session";

/** The gate: upload, storage, OCR, text and word boxes, on a real URL. */

const fixture = path.resolve(process.cwd(), "../corpus/out/in-en-001/photo.jpg");
const evidenceDir = path.resolve(process.cwd(), "../evidence");

test("OCR gate: upload, storage, text and word boxes", async ({ page, baseURL }) => {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });

  fs.mkdirSync(evidenceDir, { recursive: true });
  console.log(`gate URL: ${baseURL}`);
  console.log(`fixture: ${fixture} (${fs.statSync(fixture).size} bytes)`);

  await test.step("health chip reports a passing self-test", async () => {
    await loginAs(page, "admin", "admin-demo-pass");
    await page.goto("/");
    await page.getByTestId("nav-workbench").click();
    const chip = page.getByTestId("health-chip");
    await expect(chip).toBeVisible({ timeout: 60_000 });
    await expect(chip).toContainText("self-test passed");
    console.log(`health chip: ${await chip.textContent()}`);
  });

  await test.step("upload a phone photo of a page", async () => {
    await page.getByTestId("file-input").setInputFiles(fixture);
    await expect(page.getByTestId("result-panel")).toBeVisible({ timeout: 180_000 });
  });

  await test.step("the upload was stored", async () => {
    const storage = page.getByTestId("storage-chip");
    await expect(storage).toBeVisible();
    await expect(storage).toContainText(/stored · \d+ KB · [0-9a-f]{8}/);
    console.log(`storage chip: ${await storage.textContent()}`);
  });

  await test.step("the stored upload can be looked up again", async () => {
    const chip = (await page.getByTestId("storage-chip").textContent()) ?? "";
    const id = chip.match(/[0-9a-f]{8}/)?.[0] ?? "";
    expect(id).not.toBe("");
    const response = await page.request.get(`/api/uploads/${id}`);
    expect(response.status()).toBe(200);
    const metadata = (await response.json()) as { id: string; bytes: number };
    console.log(`stored metadata: ${JSON.stringify(metadata)}`);
    expect(metadata.bytes).toBeGreaterThan(1000);
    expect(metadata.id.startsWith(id)).toBe(true);
  });

  await test.step("OCR returned text and a verdict", async () => {
    const status = page.getByTestId("status-chip");
    await expect(status).toHaveText(/EXTRACTED|NEEDS REVIEW/);
    const text = await page.getByTestId("result-text").textContent();
    expect((text ?? "").length).toBeGreaterThan(50);
    expect(text).toContain("Certificate");
    console.log(`status: ${await status.textContent()}`);
    console.log(`text: ${(text ?? "").replace(/\s+/g, " ").slice(0, 160)}`);
  });

  await test.step("word boxes and the word list are on screen", async () => {
    await expect(page.getByTestId("word-overlay")).toBeVisible();
    const boxes = await page.getByTestId("word-box").count();
    const words = await page.getByTestId("word-list").locator("li").count();
    console.log(`word boxes drawn: ${boxes}, words listed: ${words}`);
    expect(boxes).toBeGreaterThan(20);
    expect(words).toBeGreaterThan(20);
  });

  await test.step("capture evidence", async () => {
    await page.screenshot({ path: path.join(evidenceDir, "gate-live-full.png"), fullPage: true });
    await page.locator("figure").screenshot({
      path: path.join(evidenceDir, "gate-word-boxes.png"),
    });
    const summary = {
      url: baseURL,
      fixture,
      bytes: fs.statSync(fixture).size,
      health: await page.getByTestId("health-chip").textContent(),
      status: await page.getByTestId("status-chip").textContent(),
      storage: await page.getByTestId("storage-chip").textContent(),
      text: (await page.getByTestId("result-text").textContent())?.slice(0, 400),
      wordBoxes: await page.getByTestId("word-box").count(),
      wordsListed: await page.getByTestId("word-list").locator("li").count(),
      takenAt: new Date().toISOString(),
    };
    fs.writeFileSync(
      path.join(evidenceDir, "gate-live.json"),
      JSON.stringify(summary, null, 2),
      "utf8",
    );
  });

  expect(pageErrors, `page errors: ${pageErrors.join(" | ")}`).toEqual([]);
  const realConsoleErrors = consoleErrors.filter((line) => !/WebSocket|vite/i.test(line));
  expect(realConsoleErrors, `console errors: ${realConsoleErrors.join(" | ")}`).toEqual([]);
});
