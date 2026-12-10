import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useEffect, useState } from "react";
import { decideApplication, fetchAdminApplications, fetchApplicationDetail, fetchSchemes, } from "../lib/api";
import { AdminPanel, RuleChip, outcomeStyle, outcomeText } from "./EligibilityPage";
const statusText = {
    PENDING: "Waiting",
    APPROVED: "Approved",
    REJECTED: "Not approved",
    NEEDS_DOCUMENTS: "Documents needed",
};
const statusStyle = {
    PENDING: "border-rule bg-paper text-ink-soft",
    APPROVED: "border-paddy/40 bg-paddy-soft text-paddy",
    REJECTED: "border-vermilion/40 bg-vermilion-soft text-vermilion",
    NEEDS_DOCUMENTS: "border-vermilion/40 bg-vermilion-soft text-vermilion",
};
export default function AdminPage() {
    const [tab, setTab] = useState("queue");
    const [applications, setApplications] = useState([]);
    const [pending, setPending] = useState(0);
    const [error, setError] = useState(null);
    const [schemes, setSchemes] = useState([]);
    const [schemeId, setSchemeId] = useState("");
    const [selected, setSelected] = useState(null);
    const [detail, setDetail] = useState(null);
    const [decision, setDecision] = useState("APPROVED");
    const [reason, setReason] = useState("");
    const [saving, setSaving] = useState(false);
    const [message, setMessage] = useState(null);
    async function loadQueue() {
        try {
            const data = await fetchAdminApplications();
            setApplications(data.applications);
            setPending(data.pending);
            setError(null);
        }
        catch (cause) {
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
            .catch((cause) => setError(cause instanceof Error ? cause.message : "schemes could not be loaded"));
    }, []);
    async function openApplication(item) {
        setSelected(item.id);
        setDetail(null);
        setMessage(null);
        setDecision(item.status === "PENDING" ? "APPROVED" : item.status);
        setReason(item.decision?.reason ?? "");
        try {
            setDetail((await fetchApplicationDetail(item.id)));
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "the application could not be read");
        }
    }
    async function submitDecision() {
        if (!selected)
            return;
        setSaving(true);
        setError(null);
        setMessage(null);
        try {
            const updated = await decideApplication(selected, decision, reason);
            setMessage(`Recorded: ${statusText[updated.status]} for ${updated.id}. The applicant was notified.`);
            await loadQueue();
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "the decision was not saved");
        }
        finally {
            setSaving(false);
        }
    }
    const activeScheme = schemes.find((entry) => entry.scheme === schemeId);
    return (_jsxs("section", { className: "flex flex-col gap-5", children: [_jsxs("div", { className: "flex flex-wrap items-center justify-between gap-3", children: [_jsxs("div", { children: [_jsx("h2", { className: "font-display text-xl", children: "Admin area" }), _jsx("p", { className: "mt-1 text-sm text-ink-soft", children: "The engine gives a suggestion. You record the real decision, with a reason, and the applicant is told." })] }), _jsxs("div", { className: "flex overflow-hidden rounded border border-rule text-sm", children: [_jsxs("button", { type: "button", "data-testid": "admin-tab-queue", className: `px-3 py-1.5 ${tab === "queue" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`, onClick: () => setTab("queue"), children: ["Review queue (", pending, ")"] }), _jsx("button", { type: "button", "data-testid": "admin-tab-rules", className: `px-3 py-1.5 ${tab === "rules" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`, onClick: () => setTab("rules"), children: "Rules" })] })] }), error && (_jsx("div", { role: "alert", "data-testid": "admin-error", className: "rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm", children: error })), tab === "queue" && (_jsxs("div", { className: "flex flex-col gap-4", children: [_jsxs("div", { className: "flex items-center justify-between", children: [_jsxs("p", { className: "text-sm text-ink-soft", children: [pending, " application(s) wait for a decision."] }), _jsx("button", { type: "button", className: "rounded border border-rule px-2 py-1 text-xs", onClick: () => void loadQueue(), children: "Refresh" })] }), applications.length === 0 && (_jsx("p", { className: "text-sm text-ink-soft", "data-testid": "admin-queue-empty", children: "No applications yet." })), _jsx("ul", { className: "divide-y divide-rule rounded-xl border border-rule bg-paper-raised", children: applications.map((item) => (_jsxs("li", { "data-testid": `admin-row-${item.id}`, className: "p-3", children: [_jsxs("div", { className: "flex flex-wrap items-center gap-2", children: [_jsx("span", { className: `rounded-full border px-2 py-0.5 text-xs ${statusStyle[item.status]}`, children: statusText[item.status] }), _jsx("span", { className: `rounded-full border px-2 py-0.5 text-xs ${outcomeStyle[item.outcome] ?? "border-rule"}`, children: outcomeText[item.outcome] ?? item.outcome }), _jsx("span", { className: "font-mono text-xs text-ink-faint", children: item.id }), _jsx("span", { className: "text-sm", children: item.scheme_name }), _jsx("span", { className: "text-xs text-ink-soft", children: item.owner ?? "anonymous" }), _jsx("span", { className: "text-xs text-ink-faint", children: new Date(item.created_at * 1000).toLocaleString() }), _jsx("button", { type: "button", "data-testid": `admin-open-${item.id}`, className: "ml-auto rounded border border-rule px-2 py-0.5 text-xs", onClick: () => void openApplication(item), children: "Open" }), _jsx("a", { className: "rounded border border-rule px-2 py-0.5 text-xs", href: `/api${item.report_url}`, target: "_blank", rel: "noreferrer", children: "PDF" })] }), selected === item.id && (_jsxs("div", { className: "mt-3 grid gap-3 border-t border-rule pt-3 lg:grid-cols-2", children: [_jsxs("div", { children: [_jsx("h3", { className: "font-display text-base", children: "What the engine read" }), !detail && _jsx("p", { className: "mt-1 text-sm text-ink-soft", children: "Loading\u2026" }), detail && (_jsxs(_Fragment, { children: [_jsxs("p", { className: "mt-1 text-sm text-ink-soft", children: ["Applicant: ", detail.applicant_name ?? "anonymous", " (", detail.owner ?? "no account", "). Consistency: ", detail.evaluation.consistency.status.toLowerCase(), "."] }), _jsx("ul", { className: "mt-2 max-h-64 space-y-1 overflow-auto text-sm", children: detail.evaluation.rules.map((rule) => (_jsxs("li", { className: "flex items-start gap-2", children: [_jsx(RuleChip, { rule: rule }), _jsxs("span", { className: "min-w-0 flex-1", children: [_jsx("span", { className: "block", children: rule.description }), _jsxs("span", { className: "block font-mono text-xs text-ink-faint", children: [rule.field, " = ", rule.value === null || rule.value === undefined
                                                                                        ? "not read"
                                                                                        : Array.isArray(rule.value)
                                                                                            ? rule.value.join(", ")
                                                                                            : String(rule.value), rule.value_source ? ` · ${rule.value_source}` : "", rule.confidence !== null ? ` · conf ${Math.round(rule.confidence)}%` : ""] })] })] }, rule.rule_id))) })] }))] }), _jsxs("div", { className: "flex flex-col gap-2", children: [_jsx("h3", { className: "font-display text-base", children: "Your decision" }), _jsxs("label", { className: "text-sm", children: [_jsx("span", { className: "block text-xs uppercase tracking-wide text-ink-faint", children: "Decision" }), _jsxs("select", { "data-testid": "admin-decision", className: "mt-1 w-full rounded border border-rule bg-paper px-2 py-1.5", value: decision, onChange: (event) => setDecision(event.target.value), children: [_jsx("option", { value: "APPROVED", children: "Approve the scholarship" }), _jsx("option", { value: "REJECTED", children: "Do not approve" }), _jsx("option", { value: "NEEDS_DOCUMENTS", children: "Ask for more documents" })] })] }), _jsxs("label", { className: "text-sm", children: [_jsx("span", { className: "block text-xs uppercase tracking-wide text-ink-faint", children: "Reason (required, 5 characters or more)" }), _jsx("textarea", { "data-testid": "admin-reason", className: "mt-1 h-24 w-full rounded border border-rule bg-paper p-2 text-sm", value: reason, onChange: (event) => setReason(event.target.value) })] }), _jsx("button", { type: "button", "data-testid": "admin-submit-decision", disabled: saving || reason.trim().length < 5, className: "self-start rounded-md bg-ink px-4 py-2 text-sm text-paper-raised disabled:opacity-50", onClick: () => void submitDecision(), children: saving ? "Saving…" : "Record this decision" }), message && (_jsx("p", { "data-testid": "admin-decision-message", className: "text-sm text-paddy", children: message })), item.decision && (_jsxs("p", { className: "text-xs text-ink-soft", children: ["Last decision: ", statusText[item.decision.decision], " by ", item.decision.admin, " \u00B7", " ", new Date(item.decision.at * 1000).toLocaleString()] }))] })] }))] }, item.id))) })] })), tab === "rules" && (_jsxs("div", { className: "flex flex-col gap-3", children: [_jsxs("label", { className: "flex max-w-sm flex-col gap-1 text-sm", children: [_jsx("span", { className: "text-xs uppercase tracking-wide text-ink-faint", children: "Scheme" }), _jsx("select", { "data-testid": "admin-scheme-select", className: "rounded border border-rule bg-paper-raised px-3 py-2", value: schemeId, onChange: (event) => setSchemeId(event.target.value), children: schemes.map((entry) => (_jsxs("option", { value: entry.scheme, children: [entry.name, " (v", entry.active_version, ")"] }, entry.scheme))) })] }), activeScheme && _jsx(AdminPanel, { scheme: activeScheme.scheme, onChanged: () => void fetchSchemes().then(setSchemes) })] }))] }));
}
