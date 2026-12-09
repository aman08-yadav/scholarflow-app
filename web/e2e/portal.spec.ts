import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { loginAs } from "./session";

/**
 * The whole two-role loop on the live site: the applicant sends documents, the
 * admin gets a notification, records a decision with a reason, and the
 * applicant sees both the notification and the decision.
 */
test("applicant sends, admin is notified and decides, applicant sees the decision", async ({ browser, baseURL }) => {
  const evidence = path.resolve(process.cwd(), "../evidence/portal");
  fs.mkdirSync(evidence, { recursive: true });
  const fixtures = path.resolve(process.cwd(), "../fixtures/applicants/applicant-a");

  const adminContext = await browser.newContext({ baseURL });
  const adminPage = await adminContext.newPage();
  await loginAs(adminPage, "admin", "admin-demo-pass");
  await adminPage.goto("/");
  await expect(adminPage.getByTestId("session-user")).toContainText("admin");
  await expect(adminPage.getByTestId("admin-tab-queue")).toBeVisible();
  console.log("admin logged in, queue open");

  const applicantContext = await browser.newContext({ baseURL });
  const page = await applicantContext.newPage();
  await loginAs(page, "aman", "aman-demo-pass");
  await page.goto("/");
  await expect(page.getByTestId("session-user")).toContainText("applicant");

  await page.getByTestId("scheme-select").selectOption("merit-means-sample");
  await page.getByTestId("mode-documents").click();
  await page.getByTestId("application-files").setInputFiles([
    path.join(fixtures, "marksheet.pdf"),
    path.join(fixtures, "income.pdf"),
    path.join(fixtures, "identity.pdf"),
  ]);
  const [response] = await Promise.all([
    page.waitForResponse((entry) => entry.url().includes("/applications/evaluate")),
    page.getByTestId("evaluate-application").click(),
  ]);
  const body = await response.json();
  const applicationId: string = body.application_id;
  console.log("applicant sent:", applicationId, body.outcome);
  expect(body.outcome).toBe("LIKELY_ELIGIBLE");
  await expect(page.getByTestId("eligibility-outcome")).toHaveText(/likely eligible/i);
  await page.screenshot({ path: path.join(evidence, "01-applicant-sent.png"), fullPage: false });

  await page.getByTestId("nav-applications").click();
  await expect(page.getByTestId("my-application-row").first()).toContainText("Waiting for an admin");

  // The admin is told about the new application.
  await adminPage.getByTestId("notification-bell").click();
  const newNote = adminPage
    .getByTestId("notification-item")
    .filter({ hasText: applicationId });
  await expect(newNote).toHaveCount(1);
  await expect(newNote).toContainText("New application to review");
  console.log("admin notification shows the new application");
  await adminPage.screenshot({ path: path.join(evidence, "02-admin-notified.png"), fullPage: false });
  await adminPage.getByTestId("notification-bell").click();

  // The admin opens the application and records an approval with a reason.
  await adminPage.getByTestId(`admin-open-${applicationId}`).click();
  await expect(adminPage.getByTestId("admin-decision")).toBeVisible();
  // The id keeps this reason unique across repeated runs.
  const reason = `Income and marksheet agree with the documents. Approved for one year. Ref ${applicationId}.`;
  await adminPage.getByTestId("admin-reason").fill(reason);
  await adminPage.getByTestId("admin-decision").selectOption("APPROVED");
  await expect(adminPage.getByTestId("admin-submit-decision")).toBeEnabled();
  await adminPage.getByTestId("admin-submit-decision").click();
  await expect(adminPage.getByTestId("admin-decision-message")).toContainText("Approved");
  await expect(adminPage.getByTestId(`admin-row-${applicationId}`)).toContainText("Approved");
  console.log("admin recorded APPROVED with a reason");
  await adminPage.screenshot({ path: path.join(evidence, "03-admin-decided.png"), fullPage: false });

  // The applicant is told and sees the decision and its reason.
  await page.getByTestId("notification-bell").click();
  const decisionNote = page.getByTestId("notification-item").filter({ hasText: reason });
  await expect(decisionNote).toHaveCount(1);
  await expect(decisionNote).toContainText("Scholarship approved");
  await page.screenshot({ path: path.join(evidence, "04-applicant-notified.png"), fullPage: false });
  await page.getByTestId("notification-bell").click();

  await page.getByTestId("nav-applications").click();
  const row = page.getByTestId("my-application-row").filter({ hasText: applicationId });
  await expect(row.getByTestId("application-status")).toHaveText("Scholarship approved", {
    timeout: 40_000,
  });
  await expect(row).toContainText(reason);
  await page.screenshot({ path: path.join(evidence, "05-applicant-decision.png"), fullPage: false });

  // A reason is required: the button stays disabled without one.
  await adminPage.getByTestId(`admin-open-${applicationId}`).click();
  await adminPage.getByTestId("admin-reason").fill("");
  await expect(adminPage.getByTestId("admin-submit-decision")).toBeDisabled();
  console.log("decision button is disabled with an empty reason");

  fs.writeFileSync(
    path.join(evidence, "live-two-role.json"),
    JSON.stringify({ url: baseURL, applicationId, decision: "APPROVED", reason }, null, 2),
  );

  await adminContext.close();
  await applicantContext.close();
});
