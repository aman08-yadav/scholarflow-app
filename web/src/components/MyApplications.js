import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useState } from "react";
import { fetchMyApplications } from "../lib/api";
const statusText = {
    PENDING: "Waiting for an admin",
    APPROVED: "Scholarship approved",
    REJECTED: "Scholarship not approved",
    NEEDS_DOCUMENTS: "More documents needed",
};
const statusStyle = {
    PENDING: "border-rule bg-paper text-ink-soft",
    APPROVED: "border-paddy/40 bg-paddy-soft text-paddy",
    REJECTED: "border-vermilion/40 bg-vermilion-soft text-vermilion",
    NEEDS_DOCUMENTS: "border-vermilion/40 bg-vermilion-soft text-vermilion",
};
export default function MyApplications() {
    const [items, setItems] = useState([]);
    const [error, setError] = useState(null);
    function load() {
        fetchMyApplications()
            .then(setItems)
            .catch((cause) => setError(cause instanceof Error ? cause.message : "your applications could not be loaded"));
    }
    useEffect(() => {
        load();
        // A decision made by an admin must show up without a manual reload.
        const timer = window.setInterval(load, 15_000);
        return () => window.clearInterval(timer);
    }, []);
    return (_jsxs("section", { className: "flex flex-col gap-4", children: [_jsxs("div", { className: "flex flex-wrap items-start justify-between gap-3", children: [_jsxs("div", { children: [_jsx("h2", { className: "font-display text-xl", children: "My applications" }), _jsx("p", { className: "mt-1 text-sm text-ink-soft", children: "Only an admin decides. This page shows the real decision and the reason for it." })] }), _jsx("button", { type: "button", className: "rounded border border-rule px-2 py-1 text-xs", onClick: load, children: "Refresh" })] }), error && (_jsx("div", { role: "alert", className: "rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm", children: error })), items.length === 0 && !error && (_jsx("p", { className: "text-sm text-ink-soft", children: "No application yet. Use the Apply page to send one." })), _jsx("ul", { className: "flex flex-col gap-3", children: items.map((item) => (_jsxs("li", { "data-testid": "my-application-row", className: "rounded-xl border border-rule bg-paper-raised p-4", children: [_jsxs("div", { className: "flex flex-wrap items-center gap-2", children: [_jsx("span", { "data-testid": "application-status", className: `rounded-full border px-2 py-0.5 text-xs ${statusStyle[item.status] ?? "border-rule"}`, children: statusText[item.status] ?? item.status }), _jsx("span", { className: "font-mono text-xs text-ink-faint", children: item.id }), _jsx("span", { className: "text-xs text-ink-soft", children: item.scheme_name }), _jsxs("span", { className: "text-xs text-ink-soft", children: ["engine said ", item.outcome.replace(/_/g, " ").toLowerCase()] })] }), _jsxs("p", { className: "mt-1 text-xs text-ink-faint", children: ["sent ", new Date(item.created_at * 1000).toLocaleString()] }), item.decision && (_jsxs("p", { className: "mt-2 text-sm", children: [_jsxs("strong", { children: [statusText[item.decision.decision], "."] }), " Reason: ", item.decision.reason, _jsxs("span", { className: "text-xs text-ink-faint", children: [" \u00B7 by ", item.decision.admin] })] })), _jsx("a", { className: "mt-2 inline-block rounded border border-rule px-2 py-1 text-xs", href: `/api${item.report_url}`, target: "_blank", rel: "noreferrer", children: "Open the PDF report" })] }, item.id))) })] }));
}
