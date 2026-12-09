import { useEffect, useState } from "react";
import {
  decideApplication,
  fetchAdminApplications,
  fetchApplicationDetail,
  fetchSchemes,
  type ApplicationStatus,
  type ApplicationSummary,
  type Evaluation,
  type SchemeSummary,
} from "../lib/api";
import { AdminPanel, RuleChip, outcomeStyle, outcomeText } from "./EligibilityPage";

const statusText: Record<string, string> = {
  PENDING: "Waiting",
  APPROVED: "Approved",
  REJECTED: "Not approved",
  NEEDS_DOCUMENTS: "Documents needed",
};

const statusStyle: Record<string, string> = {
  PENDING: "border-rule bg-paper text-ink-soft",
  APPROVED: "border-paddy/40 bg-paddy-soft text-paddy",
  REJECTED: "border-vermilion/40 bg-vermilion-soft text-vermilion",
  NEEDS_DOCUMENTS: "border-vermilion/40 bg-vermilion-soft text-vermilion",
};

type Detail = { evaluation: Evaluation; applicant_name?: string | null; owner?: string | null };

export default function AdminPage() {
  const [tab, setTab] = useState<"queue" | "rules">("queue");
  const [applications, setApplications] = useState<ApplicationSummary[]>([]);
  const [pending, setPending] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [schemes, setSchemes] = useState<SchemeSummary[]>([]);
  const [schemeId, setSchemeId] = useState("");

  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [decision, setDecision] = useState<ApplicationStatus>("APPROVED");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function loadQueue() {
    try {
      const data = await fetchAdminApplications();
      setApplications(data.applications);
      setPending(data.pending);
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "the queue could not be read");
    }
  }

  useEffect(() => {
    void loadQueue();
    // A new application must appear without a manual refresh.
    const timer = window.setInterval(() => void loadQueue(), 15_000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    fetchSchemes()
      .then((list) => {
        setSchemes(list);
        setSchemeId((current) => current || list[0]?.scheme || "");
      })
      .catch((cause: unknown) =>
        setError(cause instanceof Error ? cause.message : "schemes could not be loaded"),
      );
  }, []);

  async function openApplication(item: ApplicationSummary) {
    setSelected(item.id);
    setDetail(null);
    setMessage(null);
    setDecision(item.status === "PENDING" ? "APPROVED" : item.status);
    setReason(item.decision?.reason ?? "");
    try {
      setDetail((await fetchApplicationDetail(item.id)) as Detail);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "the application could not be read");
    }
  }

  async function submitDecision() {
    if (!selected) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await decideApplication(selected, decision, reason);
      setMessage(`Recorded: ${statusText[updated.status]} for ${updated.id}. The applicant was notified.`);
      await loadQueue();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "the decision was not saved");
    } finally {
      setSaving(false);
    }
  }

  const activeScheme = schemes.find((entry) => entry.scheme === schemeId);

  return (
    <section className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl">Admin area</h2>
          <p className="mt-1 text-sm text-ink-soft">
            The engine gives a suggestion. You record the real decision, with a reason, and the
            applicant is told.
          </p>
        </div>
        <div className="flex overflow-hidden rounded border border-rule text-sm">
          <button
            type="button"
            data-testid="admin-tab-queue"
            className={`px-3 py-1.5 ${tab === "queue" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`}
            onClick={() => setTab("queue")}
          >
            Review queue ({pending})
          </button>
          <button
            type="button"
            data-testid="admin-tab-rules"
            className={`px-3 py-1.5 ${tab === "rules" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`}
            onClick={() => setTab("rules")}
          >
            Rules
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" data-testid="admin-error" className="rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm">
          {error}
        </div>
      )}

      {tab === "queue" && (
        <div className="flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <p className="text-sm text-ink-soft">{pending} application(s) wait for a decision.</p>
            <button type="button" className="rounded border border-rule px-2 py-1 text-xs" onClick={() => void loadQueue()}>
              Refresh
            </button>
          </div>

          {applications.length === 0 && (
            <p className="text-sm text-ink-soft" data-testid="admin-queue-empty">
              No applications yet.
            </p>
          )}

          <ul className="divide-y divide-rule rounded-xl border border-rule bg-paper-raised">
            {applications.map((item) => (
              <li key={item.id} data-testid={`admin-row-${item.id}`} className="p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`rounded-full border px-2 py-0.5 text-xs ${statusStyle[item.status]}`}>
                    {statusText[item.status]}
                  </span>
                  <span className={`rounded-full border px-2 py-0.5 text-xs ${outcomeStyle[item.outcome] ?? "border-rule"}`}>
                    {outcomeText[item.outcome] ?? item.outcome}
                  </span>
                  <span className="font-mono text-xs text-ink-faint">{item.id}</span>
                  <span className="text-sm">{item.scheme_name}</span>
                  <span className="text-xs text-ink-soft">{item.owner ?? "anonymous"}</span>
                  <span className="text-xs text-ink-faint">
                    {new Date(item.created_at * 1000).toLocaleString()}
                  </span>
                  <button
                    type="button"
                    data-testid={`admin-open-${item.id}`}
                    className="ml-auto rounded border border-rule px-2 py-0.5 text-xs"
                    onClick={() => void openApplication(item)}
                  >
                    Open
                  </button>
                  <a
                    className="rounded border border-rule px-2 py-0.5 text-xs"
                    href={`/api${item.report_url}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    PDF
                  </a>
                </div>

                {selected === item.id && (
                  <div className="mt-3 grid gap-3 border-t border-rule pt-3 lg:grid-cols-2">
                    <div>
                      <h3 className="font-display text-base">What the engine read</h3>
                      {!detail && <p className="mt-1 text-sm text-ink-soft">Loading…</p>}
                      {detail && (
                        <>
                          <p className="mt-1 text-sm text-ink-soft">
                            Applicant: {detail.applicant_name ?? "anonymous"} ({detail.owner ?? "no account"}).
                            Consistency: {detail.evaluation.consistency.status.toLowerCase()}.
                          </p>
                          <ul className="mt-2 max-h-64 space-y-1 overflow-auto text-sm">
                            {detail.evaluation.rules.map((rule) => (
                              <li key={rule.rule_id} className="flex items-start gap-2">
                                <RuleChip rule={rule} />
                                <span className="min-w-0 flex-1">
                                  <span className="block">{rule.description}</span>
                                  <span className="block font-mono text-xs text-ink-faint">
                                    {rule.field} = {rule.value === null || rule.value === undefined
                                      ? "not read"
                                      : Array.isArray(rule.value)
                                        ? rule.value.join(", ")
                                        : String(rule.value)}
                                    {rule.value_source ? ` · ${rule.value_source}` : ""}
                                    {rule.confidence !== null ? ` · conf ${Math.round(rule.confidence)}%` : ""}
                                  </span>
                                </span>
                              </li>
                            ))}
                          </ul>
                        </>
                      )}
                    </div>

                    <div className="flex flex-col gap-2">
                      <h3 className="font-display text-base">Your decision</h3>
                      <label className="text-sm">
                        <span className="block text-xs uppercase tracking-wide text-ink-faint">Decision</span>
                        <select
                          data-testid="admin-decision"
                          className="mt-1 w-full rounded border border-rule bg-paper px-2 py-1.5"
                          value={decision}
                          onChange={(event) => setDecision(event.target.value as ApplicationStatus)}
                        >
                          <option value="APPROVED">Approve the scholarship</option>
                          <option value="REJECTED">Do not approve</option>
                          <option value="NEEDS_DOCUMENTS">Ask for more documents</option>
                        </select>
                      </label>
                      <label className="text-sm">
                        <span className="block text-xs uppercase tracking-wide text-ink-faint">
                          Reason (required, 5 characters or more)
                        </span>
                        <textarea
                          data-testid="admin-reason"
                          className="mt-1 h-24 w-full rounded border border-rule bg-paper p-2 text-sm"
                          value={reason}
                          onChange={(event) => setReason(event.target.value)}
                        />
                      </label>
                      <button
                        type="button"
                        data-testid="admin-submit-decision"
                        disabled={saving || reason.trim().length < 5}
                        className="self-start rounded-md bg-ink px-4 py-2 text-sm text-paper-raised disabled:opacity-50"
                        onClick={() => void submitDecision()}
                      >
                        {saving ? "Saving…" : "Record this decision"}
                      </button>
                      {message && (
                        <p data-testid="admin-decision-message" className="text-sm text-paddy">
                          {message}
                        </p>
                      )}
                      {item.decision && (
                        <p className="text-xs text-ink-soft">
                          Last decision: {statusText[item.decision.decision]} by {item.decision.admin} ·{" "}
                          {new Date(item.decision.at * 1000).toLocaleString()}
                        </p>
                      )}
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {tab === "rules" && (
        <div className="flex flex-col gap-3">
          <label className="flex max-w-sm flex-col gap-1 text-sm">
            <span className="text-xs uppercase tracking-wide text-ink-faint">Scheme</span>
            <select
              data-testid="admin-scheme-select"
              className="rounded border border-rule bg-paper-raised px-3 py-2"
              value={schemeId}
              onChange={(event) => setSchemeId(event.target.value)}
            >
              {schemes.map((entry) => (
                <option key={entry.scheme} value={entry.scheme}>
                  {entry.name} (v{entry.active_version})
                </option>
              ))}
            </select>
          </label>
          {activeScheme && <AdminPanel scheme={activeScheme.scheme} onChanged={() => void fetchSchemes().then(setSchemes)} />}
        </div>
      )}
    </section>
  );
}
