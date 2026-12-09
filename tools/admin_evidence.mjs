// Drive the rule-builder API: create a version, diff it, test-run it, activate
// it and roll back. Every response is written to evidence/eligibility/.
import fs from "node:fs";
import path from "node:path";

const base = process.env.BASE ?? "http://127.0.0.1:8000";
const out = path.resolve("evidence/eligibility");
fs.mkdirSync(out, { recursive: true });

async function call(method, url, body) {
  const response = await fetch(`${base}${url}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await response.text();
  let payload;
  try {
    payload = JSON.parse(text);
  } catch {
    payload = { raw: text.slice(0, 300) };
  }
  return { status: response.status, payload };
}

function save(name, data) {
  fs.writeFileSync(path.join(out, name), JSON.stringify(data, null, 2), "utf8");
}

const values = {
  annual_income: 220000,
  percentage: 77.4,
  age_on_cutoff: 21,
  state: "Punjab",
  year_of_passing: 2025,
  issue_date: "2026-02-10",
  documents_present: ["marksheet", "income_certificate", "aadhaar"],
};
const consistency = { passed: true, name_score: 0.97, dob_match: true };

const before = await call("GET", "/schemes/merit-means-sample");
save("01-scheme-active-v1.json", before.payload);
console.log("1. read active scheme:", before.status, "version", before.payload.scheme.version);

const edited = {
  name: before.payload.scheme.name,
  label: before.payload.scheme.label,
  notes: "Income ceiling lowered to Rs 2,00,000 for this demonstration.",
  rules: before.payload.scheme.rules.map((rule) =>
    rule.id === "income" ? { ...rule, value: 200000, description: "Annual family income at most Rs 2,00,000" } : rule,
  ),
};
const created = await call("POST", "/schemes/merit-means-sample/versions", edited);
save("02-version-created.json", created.payload);
console.log("2. create version:", created.status, "new version", created.payload.version);

const diff = await call("GET", "/schemes/merit-means-sample/diff?from_version=1&to_version=2");
save("03-diff-v1-v2.json", diff.payload);
console.log("3. diff:", diff.status, JSON.stringify(diff.payload.changes));

const testV1 = await call("POST", "/schemes/merit-means-sample/test-run", { version: 1, values, consistency });
save("04-test-run-v1.json", testV1.payload);
console.log("4. test-run v1 at income 220000:", testV1.status, testV1.payload.outcome);

const activated = await call("POST", "/schemes/merit-means-sample/activate", { version: 2 });
save("05-activate-v2.json", activated.payload);
console.log("5. activate v2:", activated.status, "active", activated.payload.active_version);

const testV2 = await call("POST", "/schemes/merit-means-sample/test-run", { values, consistency });
save("06-test-run-v2.json", testV2.payload);
console.log("6. test-run v2 (now active) at income 220000:", testV2.status, testV2.payload.outcome);
const incomeRule = testV2.payload.rules.find((rule) => rule.rule_id === "income");
console.log("   income rule:", incomeRule.result, "|", incomeRule.reason || incomeRule.delta);

const rolledBack = await call("POST", "/schemes/merit-means-sample/activate", { version: 1 });
save("07-rollback-v1.json", rolledBack.payload);
console.log("7. rollback to v1:", rolledBack.status, "active", rolledBack.payload.active_version);

const list = await call("GET", "/schemes");
save("08-scheme-list.json", list.payload);
console.log(
  "8. schemes:",
  list.payload.schemes.map((scheme) => `${scheme.scheme}@v${scheme.active_version} (${scheme.versions.length} versions)`).join(", "),
);
