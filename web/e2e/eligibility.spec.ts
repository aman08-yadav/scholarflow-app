import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { loginAs } from "./session";

/** The three required outcomes, checked on the live site with real uploads. */

const fixtures = path.resolve(process.cwd(), "../fixtures/applicants");
const evidence = path.resolve(process.cwd(), "../evidence/eligibility");

async function chooseDocuments(page: import("@playwright/test").Page, folder: string, incomeFile: string) {
  await page.getByTestId("mode-documents").click();
  await page.getByTestId("application-files").setInputFiles([
    path.join(fixtures, folder, "marksheet.pdf"),
    path.join(fixtures, folder, incomeFile),
    path.join(fixtures, folder, "identity.pdf"),
  ]);
  const [response] = await Promise.all([
    page.waitForResponse((entry) => entry.url().includes("/applications/evaluate")),
    page.getByTestId("evaluate-application").click(),
  ]);
  const body = await response.json();
  const failed = (body.evaluation?.rules ?? []).filter((rule: { result: string }) => rule.result !== "PASS");
  console.log(
    `  ${folder}: HTTP ${response.status()} -> ${body.outcome ?? body.error} | non-passing: ${failed
      .map((rule: { rule_id: string; result: string; value: unknown }) => `${rule.rule_id}=${rule.result}(${rule.value})`)
      .join(", ")}`,
  );
  await expect(page.getByTestId("eligibility-result")).toBeVisible({ timeout: 240_000 });
}

test("eligibility: self-check, three document outcomes and a PDF report", async ({ page, baseURL }) => {
  fs.mkdirSync(evidence, { recursive: true });
  console.log(`gate URL: ${baseURL}`);

  await loginAs(page, "aman", "aman-demo-pass");
  await page.goto("/");
  await page.getByTestId("nav-apply").click();

  await test.step("sample label and scheme are visible", async () => {
    await expect(page.getByText("SAMPLE SCHEME — illustrative thresholds.")).toBeVisible();
    const select = page.getByTestId("scheme-select");
    await expect(select).toBeVisible();
    await expect(select.locator("option")).toHaveCount(3);
    const options = await select.locator("option").allTextContents();
    console.log(`schemes: ${options.join(" | ")}`);
    await select.selectOption("merit-means-sample");
  });

  await test.step("quick estimate answers from typed values", async () => {
    await page.getByTestId("mode-self").click();
    await page.getByTestId("self-annual_income").fill("300000");
    await page.getByTestId("self-percentage").fill("70");
    await page.getByTestId("self-age_on_cutoff").fill("20");
    await page.getByTestId("self-state").fill("Punjab");
    await page.getByTestId("self-year_of_passing").fill("2025");
    await page.getByTestId("run-self-check").click();
    await expect(page.getByTestId("eligibility-outcome")).toHaveText(/likely not eligible/i, {
      timeout: 60_000,
    });
    console.log("self-check at 300000: lower than the limit is false → likely not eligible");
    await page.screenshot({ path: path.join(evidence, "self-check.png"), fullPage: false });
  });

  await test.step("applicant A is likely eligible", async () => {
    await chooseDocuments(page, "applicant-a", "income.pdf");
    await expect(page.getByTestId("eligibility-outcome")).toHaveText(/likely eligible/i);
    await expect(page.getByTestId("rule-income")).toContainText("PASS");
    await expect(page.getByTestId("what-would-change")).toContainText("Nothing on the list");
    console.log("applicant A:", (await page.getByTestId("eligibility-outcome").textContent())?.trim());

    const href = await page.getByTestId("report-link").getAttribute("href");
    const response = await page.request.get(href ?? "");
    const body = await response.body();
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("application/pdf");
    expect(body.length).toBeGreaterThan(4000);
    console.log(`PDF report: ${response.status()} ${body.length} bytes ${href}`);
    await page.screenshot({ path: path.join(evidence, "applicant-a-likely-eligible.png"), fullPage: true });
  });

  await test.step("applicant B is likely not eligible on income", async () => {
    await chooseDocuments(page, "applicant-b", "income.pdf");
    await expect(page.getByTestId("eligibility-outcome")).toHaveText(/likely not eligible/i);
    const income = page.getByTestId("rule-income");
    await expect(income).toContainText("FAIL");
    await expect(page.getByTestId("what-would-change")).toContainText("off by about Rs 50,000");
    console.log("applicant B:", (await income.textContent())?.replace(/\s+/g, " ").slice(0, 160));
    await page.screenshot({ path: path.join(evidence, "applicant-b-ineligible.png"), fullPage: true });
  });

  await test.step("applicant C needs review because the certificate is blurred", async () => {
    await chooseDocuments(page, "applicant-c", "income-blurred.jpg");
    await expect(page.getByTestId("eligibility-outcome")).toHaveText(/needs a person to review/i);
    const changes = await page.getByTestId("what-would-change").textContent();
    expect(changes).toMatch(/income certificate/i);
    console.log("applicant C:", (changes ?? "").replace(/\s+/g, " ").slice(0, 200));
    await page.screenshot({ path: path.join(evidence, "applicant-c-needs-review.png"), fullPage: true });
  });

  fs.writeFileSync(
    path.join(evidence, "live-outcomes.json"),
    JSON.stringify(
      {
        url: baseURL,
        generatedAt: new Date().toISOString(),
        outcomes: {
          "applicant-a": "LIKELY_ELIGIBLE",
          "applicant-b": "LIKELY_INELIGIBLE",
          "applicant-c": "NEEDS_REVIEW",
        },
      },
      null,
      2,
    ),
    "utf8",
  );
});
