import { useEffect, useMemo, useState } from "react";
import {
  activateVersion,
  createSchemeVersion,
  diffVersions,
  evaluateApplication,
  fetchSchemeDocument,
  fetchSchemes,
  selfCheck,
  type ApplicationResponse,
  type Evaluation,
  type RuleResult,
  type SchemeDiff,
  type SchemeSummary,
} from "../lib/api";

export const outcomeStyle: Record<string, string> = {
  LIKELY_ELIGIBLE: "border-paddy/40 bg-paddy-soft text-paddy",
  LIKELY_INELIGIBLE: "border-vermilion/40 bg-vermilion-soft text-vermilion",
  NEEDS_REVIEW: "border-ink-faint/40 bg-paper text-ink",
  BLOCKED_DUPLICATE: "border-vermilion/60 bg-vermilion-soft text-vermilion",
};

export const outcomeText: Record<string, string> = {
  LIKELY_ELIGIBLE: "Likely eligible",
  LIKELY_INELIGIBLE: "Likely not eligible",
  NEEDS_REVIEW: "Needs a person to review",
  BLOCKED_DUPLICATE: "Already applied",
};

export function RuleChip({ rule }: { rule: RuleResult }) {
  const style =
    rule.result === "PASS"
      ? "border-paddy/40 bg-paddy-soft text-paddy"
      : rule.result === "FAIL"
        ? "border-vermilion/40 bg-vermilion-soft text-vermilion"
        : "border-rule bg-paper text-ink-soft";
  const icon = rule.result === "PASS" ? "✓" : rule.result === "FAIL" ? "✕" : "?";
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs ${style}`}>
      <span aria-hidden="true">{icon}</span>
      {rule.result}
    </span>
  );
}

function ResultView({ evaluation, application }: { evaluation: Evaluation; application: ApplicationResponse | null }) {
  return (
    <div className="flex flex-col gap-4" data-testid="eligibility-result">
      <div className="rounded-xl border border-rule bg-paper-raised p-5">
        <p className="text-xs uppercase tracking-wide text-ink-faint">{evaluation.scheme.label}</p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <span
            data-testid="eligibility-outcome"
            className={`rounded-full border px-3 py-1 text-sm font-medium ${outcomeStyle[evaluation.outcome] ?? "border-rule"}`}
          >
            {outcomeText[evaluation.outcome] ?? evaluation.outcome}
          </span>
          <span className="rounded-full border border-rule px-3 py-1 text-xs text-ink-soft">
            {evaluation.scheme.name} · v{evaluation.scheme.version}
          </span>
          {evaluation.rules.some((rule) => rule.severity === "SOFT") && (
            <span className="rounded-full border border-rule px-3 py-1 text-xs text-ink-soft">
              ranking {evaluation.score}/100
            </span>
          )}
          {evaluation.self_reported && (
            <span className="rounded-full border border-vermilion/40 bg-vermilion-soft px-3 py-1 text-xs text-vermilion">
              self-reported estimate — no document was read
            </span>
          )}
        </div>

        <p className="mt-3 text-sm text-ink-soft">
          {evaluation.consistency.passed
            ? `Cross-document check passed (lowest name similarity ${evaluation.consistency.name_score ?? "n/a"}).`
            : `Cross-document check: ${evaluation.consistency.status.toLowerCase()}.`}
        </p>

        {application?.report_url && (
          <a
            data-testid="report-link"
            className="mt-3 inline-block rounded-md border border-rule px-3 py-1.5 text-sm hover:bg-paper"
            href={`/api${application.report_url}`}
            target="_blank"
            rel="noreferrer"
          >
            Open the PDF report
          </a>
        )}
      </div>

      <div className="rounded-xl border border-rule bg-paper-raised p-5">
        <h2 className="font-display text-lg">Conditions</h2>
        <ul className="mt-3 divide-y divide-rule">
          {evaluation.rules.map((rule) => (
            <li key={rule.rule_id} data-testid={`rule-${rule.rule_id}`} className="flex flex-wrap items-start gap-3 py-2">
              <span className="w-16 shrink-0">
                <RuleChip rule={rule} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm">{rule.description}</span>
                <span className="mt-0.5 block font-mono text-xs text-ink-faint">
                  {rule.field}
                  {rule.value !== null && rule.value !== undefined ? ` = ${Array.isArray(rule.value) ? rule.value.join(", ") : String(rule.value)}` : " = not read"}
                  {rule.value_source ? ` · from ${rule.value_source}` : ""}
                  {rule.confidence !== null ? ` · conf ${Math.round(rule.confidence)}%` : ""}
                  {rule.severity === "SOFT" && rule.weight ? ` · soft, weight ${rule.weight}` : ""}
                </span>
                {rule.reason && <span className="mt-0.5 block text-xs text-ink-soft">{rule.reason}</span>}
              </span>
            </li>
          ))}
        </ul>
      </div>

      <div className="rounded-xl border border-rule bg-paper-raised p-5" data-testid="what-would-change">
        <h2 className="font-display text-lg">What would change this result</h2>
        {evaluation.what_would_change.length === 0 ? (
          <p className="mt-2 text-sm text-ink-soft">
            Nothing on the list: every hard condition passed on a well-read value.
          </p>
        ) : (
          <ul className="mt-2 space-y-1 text-sm text-ink-soft">
            {evaluation.what_would_change.map((line) => (
              <li key={line}>— {line}</li>
            ))}
          </ul>
        )}
        <p className="mt-3 border-t border-rule pt-3 text-xs text-ink-soft">{evaluation.disclaimer}</p>
      </div>
    </div>
  );
}

export function AdminPanel({ scheme, onChanged }: { scheme: string; onChanged: () => void }) {
  const [history, setHistory] = useState<{ version: number; active: boolean; rule_count: number }[]>([]);
  const [editor, setEditor] = useState("");
  const [diff, setDiff] = useState<SchemeDiff[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      const data = await fetchSchemeDocument(scheme);
      setHistory(data.history);
      setEditor(JSON.stringify(data.scheme, null, 2));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "could not load the scheme");
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scheme]);

  async function save() {
    setError(null);
    setMessage(null);
    try {
      const payload = JSON.parse(editor) as Record<string, unknown>;
      const created = await createSchemeVersion(scheme, payload);
      setMessage(`Saved as version ${created.version}. It is not active yet.`);
      await load();
      onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "the scheme could not be saved");
    }
  }

  async function activate(version: number) {
    setError(null);
    setMessage(null);
    try {
      await activateVersion(scheme, version);
      setMessage(`Version ${version} is now active. Old evaluations keep their version.`);
      await load();
      onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "the version could not be activated");
    }
  }

  async function showDiff() {
    const latest = Math.max(...history.map((entry) => entry.version));
    const active = history.find((entry) => entry.active)?.version ?? 1;
    try {
      setDiff(await diffVersions(scheme, active, latest));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "the diff could not be read");
    }
  }

  return (
    <details className="rounded-xl border border-rule bg-paper-raised p-5">
      <summary className="cursor-pointer font-display text-lg">Admin: rules and versions</summary>
      <div className="mt-3 flex flex-col gap-3">
        <ul className="text-sm" data-testid="admin-versions">
          {history.map((entry) => (
            <li key={entry.version} className="flex items-center gap-3 border-b border-rule py-1.5">
              <span className="font-mono text-xs">v{entry.version}</span>
              <span className="text-xs text-ink-soft">{entry.rule_count} top-level rules</span>
              {entry.active ? (
                <span className="rounded-full border border-paddy/40 bg-paddy-soft px-2 py-0.5 text-xs text-paddy">active</span>
              ) : (
                <button
                  type="button"
                  data-testid={`admin-activate-${entry.version}`}
                  className="rounded border border-rule px-2 py-0.5 text-xs hover:bg-paper"
                  onClick={() => void activate(entry.version)}
                >
                  activate
                </button>
              )}
            </li>
          ))}
        </ul>
        <div className="flex gap-2">
          <button type="button" className="rounded border border-rule px-2 py-1 text-xs" onClick={() => void showDiff()}>
            Compare active with latest
          </button>
          <button type="button" className="rounded border border-rule px-2 py-1 text-xs" onClick={() => void load()}>
            Reload
          </button>
        </div>
        {diff && (
          <pre data-testid="admin-diff" className="max-h-40 overflow-auto rounded border border-rule p-2 font-mono text-xs">
            {diff.length === 0 ? "no changes" : JSON.stringify(diff, null, 2)}
          </pre>
        )}
        <textarea
          data-testid="admin-editor"
          className="h-56 w-full rounded border border-rule bg-paper p-2 font-mono text-xs"
          value={editor}
          onChange={(event) => setEditor(event.target.value)}
        />
        <button
          type="button"
          data-testid="admin-save"
          className="self-start rounded-md bg-ink px-4 py-2 text-sm text-paper-raised"
          onClick={() => void save()}
        >
          Save as a new version
        </button>
        {message && <p className="text-sm text-paddy">{message}</p>}
        {error && <p className="text-sm text-vermilion">{error}</p>}
      </div>
    </details>
  );
}

export default function EligibilityPage({ showAdmin = true }: { showAdmin?: boolean }) {
  const [schemes, setSchemes] = useState<SchemeSummary[]>([]);
  const [schemeId, setSchemeId] = useState("");
  const [mode, setMode] = useState<"documents" | "self">("documents");
  const [files, setFiles] = useState<File[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [documents, setDocuments] = useState<string[]>(["marksheet", "income_certificate"]);
  const [result, setResult] = useState<{ evaluation: Evaluation; application: ApplicationResponse | null } | null>(null);
  const [duplicate, setDuplicate] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const active = useMemo(() => schemes.find((entry) => entry.scheme === schemeId), [schemes, schemeId]);

  async function loadSchemes() {
    try {
      const list = await fetchSchemes();
      setSchemes(list);
      // Use the live value, not the one captured when this call started: a slow
      // response must never overwrite a scheme the person already chose.
      setSchemeId((current) => current || list[0]?.scheme || "");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "schemes could not be loaded");
    }
  }

  useEffect(() => {
    void loadSchemes();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function typedValues(): Record<string, unknown> {
    const out: Record<string, unknown> = {};
    const numeric = new Set(["annual_income", "percentage", "age_on_cutoff", "year_of_passing"]);
    for (const [key, value] of Object.entries(values)) {
      if (value === "") continue;
      out[key] = numeric.has(key) ? Number(value) : value;
    }
    out.documents_present = documents;
    return out;
  }

  async function runSelfCheck() {
    setBusy(true);
    setError(null);
    setResult(null);
    setDuplicate(null);
    try {
      const evaluation = await selfCheck(schemeId, typedValues());
      setResult({ evaluation, application: null });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "the check failed");
    } finally {
      setBusy(false);
    }
  }

  async function runEvaluate() {
    if (files.length === 0) {
      setError("Choose at least one document.");
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    setDuplicate(null);
    try {
      const response = await evaluateApplication(schemeId, files, {}, `web-${Date.now()}`);
      if (response.duplicate) {
        setDuplicate(response.message ?? "This student already applied for this scheme.");
        return;
      }
      if (response.evaluation) {
        setResult({ evaluation: response.evaluation, application: response });
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "the evaluation failed");
    } finally {
      setBusy(false);
    }
  }

  const fields: [string, string][] = [
    ["annual_income", "Annual family income (Rs)"],
    ["percentage", "Marks (%)"],
    ["age_on_cutoff", "Age on 1 July"],
    ["state", "State of domicile"],
    ["category", "Category (SC, ST, OBC, EWS, GENERAL)"],
    ["gender", "Gender (M or F)"],
    ["course_level", "Course level (Class 12, UG, PG, Diploma)"],
    ["year_of_passing", "Year of passing"],
  ];

  return (
    <section className="flex flex-col gap-5">
      <div className="rounded-xl border border-vermilion/40 bg-vermilion-soft/60 px-4 py-3 text-sm">
        <strong>SAMPLE SCHEME — illustrative thresholds.</strong> These numbers are not
        a real scholarship's rules. A person decides every application.
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-xs uppercase tracking-wide text-ink-faint">Scheme</span>
          <select
            data-testid="scheme-select"
            className="rounded border border-rule bg-paper-raised px-3 py-2"
            value={schemeId}
            onChange={(event) => {
              setSchemeId(event.target.value);
              setResult(null);
            }}
          >
            {schemes.map((entry) => (
              <option key={entry.scheme} value={entry.scheme}>
                {entry.name} (v{entry.active_version})
              </option>
            ))}
          </select>
        </label>
        <div className="flex overflow-hidden rounded border border-rule">
          <button
            type="button"
            data-testid="mode-documents"
            className={`px-3 py-2 text-sm ${mode === "documents" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`}
            onClick={() => {
              setMode("documents");
              // A self-reported estimate must not sit next to a document result.
              setResult(null);
              setDuplicate(null);
            }}
          >
            Check my documents
          </button>
          <button
            type="button"
            data-testid="mode-self"
            className={`px-3 py-2 text-sm ${mode === "self" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`}
            onClick={() => {
              setMode("self");
              setResult(null);
              setDuplicate(null);
            }}
          >
            Quick estimate
          </button>
        </div>
      </div>

      {mode === "documents" ? (
        <div className="rounded-xl border border-rule bg-paper-raised p-5">
          <h2 className="font-display text-lg">Check against a scheme</h2>
          <p className="mt-1 text-sm text-ink-soft">
            Send the marksheet, the income certificate and one identity document. Every value
            is read from the documents, and values agree across them.
          </p>
          <input
            data-testid="application-files"
            type="file"
            multiple
            accept="application/pdf,image/png,image/jpeg,image/tiff,image/webp"
            className="mt-3 block text-sm"
            onChange={(event) => setFiles(Array.from(event.target.files ?? []))}
          />
          <button
            type="button"
            data-testid="evaluate-application"
            disabled={busy}
            className="mt-3 rounded-md bg-ink px-4 py-2 text-sm text-paper-raised disabled:opacity-50"
            onClick={() => void runEvaluate()}
          >
            {busy ? "Reading the documents…" : "Check eligibility"}
          </button>
          {files.length > 0 && (
            <ul className="mt-2 text-xs text-ink-soft">
              {files.map((file) => (
                <li key={file.name}>{file.name}</li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <div className="rounded-xl border border-rule bg-paper-raised p-5">
          <h2 className="font-display text-lg">Quick estimate</h2>
          <p className="mt-1 text-sm text-ink-soft">
            Type the values to see what a scheme would say. This is a self-reported estimate,
            not a document-based result.
          </p>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {fields.map(([key, label]) => (
              <label key={key} className="flex flex-col gap-1 text-sm">
                <span className="text-xs uppercase tracking-wide text-ink-faint">{label}</span>
                <input
                  data-testid={`self-${key}`}
                  className="rounded border border-rule bg-paper px-2 py-1.5"
                  value={values[key] ?? ""}
                  onChange={(event) => setValues((current) => ({ ...current, [key]: event.target.value }))}
                />
              </label>
            ))}
          </div>
          <fieldset className="mt-3 text-sm">
            <legend className="text-xs uppercase tracking-wide text-ink-faint">Documents I have</legend>
            {["marksheet", "income_certificate", "aadhaar", "pan", "category_certificate"].map((doc) => (
              <label key={doc} className="mr-3 inline-flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={documents.includes(doc)}
                  onChange={(event) =>
                    setDocuments((current) =>
                      event.target.checked ? [...current, doc] : current.filter((item) => item !== doc),
                    )
                  }
                />
                {doc.replace(/_/g, " ")}
              </label>
            ))}
          </fieldset>
          <button
            type="button"
            data-testid="run-self-check"
            disabled={busy}
            className="mt-3 rounded-md bg-ink px-4 py-2 text-sm text-paper-raised disabled:opacity-50"
            onClick={() => void runSelfCheck()}
          >
            {busy ? "Checking…" : "Show the estimate"}
          </button>
        </div>
      )}

      {showAdmin && active && <AdminPanel scheme={active.scheme} onChanged={() => void loadSchemes()} />}

      {error && (
        <div role="alert" className="rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm">
          {error}
        </div>
      )}
      {duplicate && (
        <div role="alert" data-testid="duplicate-message" className="rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm">
          {duplicate}
        </div>
      )}
      {result && <ResultView evaluation={result.evaluation} application={result.application} />}
    </section>
  );
}
