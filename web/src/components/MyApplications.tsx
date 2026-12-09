import { useEffect, useState } from "react";
import { fetchMyApplications, type ApplicationSummary } from "../lib/api";

const statusText: Record<string, string> = {
  PENDING: "Waiting for an admin",
  APPROVED: "Scholarship approved",
  REJECTED: "Scholarship not approved",
  NEEDS_DOCUMENTS: "More documents needed",
};

const statusStyle: Record<string, string> = {
  PENDING: "border-rule bg-paper text-ink-soft",
  APPROVED: "border-paddy/40 bg-paddy-soft text-paddy",
  REJECTED: "border-vermilion/40 bg-vermilion-soft text-vermilion",
  NEEDS_DOCUMENTS: "border-vermilion/40 bg-vermilion-soft text-vermilion",
};

export default function MyApplications() {
  const [items, setItems] = useState<ApplicationSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  function load() {
    fetchMyApplications()
      .then(setItems)
      .catch((cause: unknown) =>
        setError(cause instanceof Error ? cause.message : "your applications could not be loaded"),
      );
  }

  useEffect(() => {
    load();
    // A decision made by an admin must show up without a manual reload.
    const timer = window.setInterval(load, 15_000);
    return () => window.clearInterval(timer);
  }, []);

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-xl">My applications</h2>
          <p className="mt-1 text-sm text-ink-soft">
            Only an admin decides. This page shows the real decision and the reason for it.
          </p>
        </div>
        <button type="button" className="rounded border border-rule px-2 py-1 text-xs" onClick={load}>
          Refresh
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm">
          {error}
        </div>
      )}

      {items.length === 0 && !error && (
        <p className="text-sm text-ink-soft">No application yet. Use the Apply page to send one.</p>
      )}

      <ul className="flex flex-col gap-3">
        {items.map((item) => (
          <li
            key={item.id}
            data-testid="my-application-row"
            className="rounded-xl border border-rule bg-paper-raised p-4"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span
                data-testid="application-status"
                className={`rounded-full border px-2 py-0.5 text-xs ${statusStyle[item.status] ?? "border-rule"}`}
              >
                {statusText[item.status] ?? item.status}
              </span>
              <span className="font-mono text-xs text-ink-faint">{item.id}</span>
              <span className="text-xs text-ink-soft">{item.scheme_name}</span>
              <span className="text-xs text-ink-soft">
                engine said {item.outcome.replace(/_/g, " ").toLowerCase()}
              </span>
            </div>
            <p className="mt-1 text-xs text-ink-faint">
              sent {new Date(item.created_at * 1000).toLocaleString()}
            </p>
            {item.decision && (
              <p className="mt-2 text-sm">
                <strong>{statusText[item.decision.decision]}.</strong> Reason: {item.decision.reason}
                <span className="text-xs text-ink-faint"> · by {item.decision.admin}</span>
              </p>
            )}
            <a
              className="mt-2 inline-block rounded border border-rule px-2 py-1 text-xs"
              href={`/api${item.report_url}`}
              target="_blank"
              rel="noreferrer"
            >
              Open the PDF report
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
