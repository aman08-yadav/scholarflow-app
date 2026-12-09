// Proves the two roles against the running API: applicant applies, admin is
// notified, admin decides with a reason, applicant is notified and sees it.
import fs from "node:fs";
import path from "node:path";

const API = process.env.SF_API ?? "http://127.0.0.1:8000";
const out = path.resolve(process.cwd(), "../evidence/portal");
fs.mkdirSync(out, { recursive: true });

const save = (name, value) => fs.writeFileSync(path.join(out, name), JSON.stringify(value, null, 2));

async function postJson(url, body, token) {
  const response = await fetch(`${API}${url}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(`${url} -> ${response.status} ${JSON.stringify(data)}`);
  return data;
}

async function get(url, token) {
  const response = await fetch(`${API}${url}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  const data = await response.json();
  if (!response.ok) throw new Error(`${url} -> ${response.status} ${JSON.stringify(data)}`);
  return data;
}

async function apply(token) {
  const dir = path.resolve(process.cwd(), "../fixtures/applicants/applicant-a");
  const form = new FormData();
  form.append("scheme_id", "merit-means-sample");
  for (const name of ["marksheet.pdf", "income.pdf", "identity.pdf"]) {
    const bytes = fs.readFileSync(path.join(dir, name));
    form.append("files", new Blob([bytes], { type: "application/pdf" }), name);
  }
  const response = await fetch(`${API}/applications/evaluate`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(`evaluate -> ${response.status} ${JSON.stringify(data)}`);
  return data;
}

const admin = await postJson("/auth/login", { username: "admin", password: "admin-demo-pass" });
const applicant = await postJson("/auth/login", { username: "aman", password: "aman-demo-pass" });
save("01-login.json", { admin: admin.user, applicant: applicant.user });
console.log("login:", admin.user.role, admin.user.username, "|", applicant.user.role, applicant.user.username);

const applied = await apply(applicant.token);
save("02-application.json", { application_id: applied.application_id, outcome: applied.outcome });
console.log("applicant sent:", applied.application_id, applied.outcome);

const adminNotes = await get("/notifications", admin.token);
save("03-admin-notifications.json", { unread: adminNotes.unread, first: adminNotes.notifications[0] });
console.log("admin notifications:", adminNotes.unread, "unread ->", adminNotes.notifications[0]?.title);

const queue = await get("/admin/applications", admin.token);
const mine = queue.applications.find((item) => item.id === applied.application_id);
save("04-admin-queue.json", { pending: queue.pending, application: mine });
console.log("admin queue:", queue.pending, "pending; this one is", mine?.status, "/", mine?.outcome);

const denied = await fetch(`${API}/admin/applications/${applied.application_id}/decision`, {
  method: "POST",
  headers: { "Content-Type": "application/json", Authorization: `Bearer ${applicant.token}` },
  body: JSON.stringify({ decision: "APPROVED", reason: "applicant tries to approve own case" }),
});
console.log("applicant tries to decide ->", denied.status);
if (denied.status !== 403) throw new Error("an applicant must not be able to decide");

const shorthand = await fetch(`${API}/admin/applications/${applied.application_id}/decision`, {
  method: "POST",
  headers: { "Content-Type": "application/json", Authorization: `Bearer ${admin.token}` },
  body: JSON.stringify({ decision: "APPROVED", reason: "ok" }),
});
console.log("reason shorter than 5 characters ->", shorthand.status);
if (shorthand.status !== 422) throw new Error("a short reason must be refused");

const decided = await postJson(
  "/admin/applications/" + applied.application_id + "/decision",
  { decision: "APPROVED", reason: "Income certificate and marksheet agree. Approved for one year." },
  admin.token,
);
save("05-decision.json", decided.application);
console.log("admin decided:", decided.application.status, "by reason:", decided.application.decision?.reason);

const applicantNotes = await get("/notifications", applicant.token);
save("06-applicant-notifications.json", {
  unread: applicantNotes.unread,
  first: applicantNotes.notifications[0],
});
console.log("applicant notifications:", applicantNotes.unread, "unread ->", applicantNotes.notifications[0]?.title);

const myApplications = await get("/my/applications", applicant.token);
save("07-my-applications.json", myApplications);
console.log("applicant sees:", myApplications.applications[0]?.id, myApplications.applications[0]?.status);

const unknown = await get("/auth/me", "not-a-real-token").catch((error) => error.message);
console.log("bad token ->", String(unknown).slice(0, 60));
