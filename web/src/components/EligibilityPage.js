import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useMemo, useState } from "react";
import { activateVersion, createSchemeVersion, diffVersions, evaluateApplication, fetchSchemeDocument, fetchSchemes, selfCheck, } from "../lib/api";
export const outcomeStyle = {
    LIKELY_ELIGIBLE: "border-paddy/40 bg-paddy-soft text-paddy",
    LIKELY_INELIGIBLE: "border-vermilion/40 bg-vermilion-soft text-vermilion",
    NEEDS_REVIEW: "border-ink-faint/40 bg-paper text-ink",
    BLOCKED_DUPLICATE: "border-vermilion/60 bg-vermilion-soft text-vermilion",
};
export const outcomeText = {
    LIKELY_ELIGIBLE: "Likely eligible",
    LIKELY_INELIGIBLE: "Likely not eligible",
    NEEDS_REVIEW: "Needs a person to review",
    BLOCKED_DUPLICATE: "Already applied",
};
export function RuleChip({ rule }) {
    const style = rule.result === "PASS"
        ? "border-paddy/40 bg-paddy-soft text-paddy"
        : rule.result === "FAIL"
            ? "border-vermilion/40 bg-vermilion-soft text-vermilion"
            : "border-rule bg-paper text-ink-soft";
    const icon = rule.result === "PASS" ? "✓" : rule.result === "FAIL" ? "✕" : "?";
    return (_jsxs("span", { className: `inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs ${style}`, children: [_jsx("span", { "aria-hidden": "true", children: icon }), rule.result] }));
}
function ResultView({ evaluation, application }) {
    return (_jsxs("div", { className: "flex flex-col gap-4", "data-testid": "eligibility-result", children: [_jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-5", children: [_jsx("p", { className: "text-xs uppercase tracking-wide text-ink-faint", children: evaluation.scheme.label }), _jsxs("div", { className: "mt-2 flex flex-wrap items-center gap-2", children: [_jsx("span", { "data-testid": "eligibility-outcome", className: `rounded-full border px-3 py-1 text-sm font-medium ${outcomeStyle[evaluation.outcome] ?? "border-rule"}`, children: outcomeText[evaluation.outcome] ?? evaluation.outcome }), _jsxs("span", { className: "rounded-full border border-rule px-3 py-1 text-xs text-ink-soft", children: [evaluation.scheme.name, " \u00B7 v", evaluation.scheme.version] }), evaluation.rules.some((rule) => rule.severity === "SOFT") && (_jsxs("span", { className: "rounded-full border border-rule px-3 py-1 text-xs text-ink-soft", children: ["ranking ", evaluation.score, "/100"] })), evaluation.self_reported && (_jsx("span", { className: "rounded-full border border-vermilion/40 bg-vermilion-soft px-3 py-1 text-xs text-vermilion", children: "self-reported estimate \u2014 no document was read" }))] }), _jsx("p", { className: "mt-3 text-sm text-ink-soft", children: evaluation.consistency.passed
                            ? `Cross-document check passed (lowest name similarity ${evaluation.consistency.name_score ?? "n/a"}).`
                            : `Cross-document check: ${evaluation.consistency.status.toLowerCase()}.` }), application?.report_url && (_jsx("a", { "data-testid": "report-link", className: "mt-3 inline-block rounded-md border border-rule px-3 py-1.5 text-sm hover:bg-paper", href: `/api${application.report_url}`, target: "_blank", rel: "noreferrer", children: "Open the PDF report" }))] }), _jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-5", children: [_jsx("h2", { className: "font-display text-lg", children: "Conditions" }), _jsx("ul", { className: "mt-3 divide-y divide-rule", children: evaluation.rules.map((rule) => (_jsxs("li", { "data-testid": `rule-${rule.rule_id}`, className: "flex flex-wrap items-start gap-3 py-2", children: [_jsx("span", { className: "w-16 shrink-0", children: _jsx(RuleChip, { rule: rule }) }), _jsxs("span", { className: "min-w-0 flex-1", children: [_jsx("span", { className: "block text-sm", children: rule.description }), _jsxs("span", { className: "mt-0.5 block font-mono text-xs text-ink-faint", children: [rule.field, rule.value !== null && rule.value !== undefined ? ` = ${Array.isArray(rule.value) ? rule.value.join(", ") : String(rule.value)}` : " = not read", rule.value_source ? ` · from ${rule.value_source}` : "", rule.confidence !== null ? ` · conf ${Math.round(rule.confidence)}%` : "", rule.severity === "SOFT" && rule.weight ? ` · soft, weight ${rule.weight}` : ""] }), rule.reason && _jsx("span", { className: "mt-0.5 block text-xs text-ink-soft", children: rule.reason })] })] }, rule.rule_id))) })] }), _jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-5", "data-testid": "what-would-change", children: [_jsx("h2", { className: "font-display text-lg", children: "What would change this result" }), evaluation.what_would_change.length === 0 ? (_jsx("p", { className: "mt-2 text-sm text-ink-soft", children: "Nothing on the list: every hard condition passed on a well-read value." })) : (_jsx("ul", { className: "mt-2 space-y-1 text-sm text-ink-soft", children: evaluation.what_would_change.map((line) => (_jsxs("li", { children: ["\u2014 ", line] }, line))) })), _jsx("p", { className: "mt-3 border-t border-rule pt-3 text-xs text-ink-soft", children: evaluation.disclaimer })] })] }));
}
export function AdminPanel({ scheme, onChanged }) {
    const [history, setHistory] = useState([]);
    const [editor, setEditor] = useState("");
    const [diff, setDiff] = useState(null);
    const [message, setMessage] = useState(null);
    const [error, setError] = useState(null);
    async function load() {
        try {
            const data = await fetchSchemeDocument(scheme);
            setHistory(data.history);
            setEditor(JSON.stringify(data.scheme, null, 2));
        }
        catch (cause) {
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
            const payload = JSON.parse(editor);
            const created = await createSchemeVersion(scheme, payload);
            setMessage(`Saved as version ${created.version}. It is not active yet.`);
            await load();
            onChanged();
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "the scheme could not be saved");
        }
    }
    async function activate(version) {
        setError(null);
        setMessage(null);
        try {
            await activateVersion(scheme, version);
            setMessage(`Version ${version} is now active. Old evaluations keep their version.`);
            await load();
            onChanged();
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "the version could not be activated");
        }
    }
    async function showDiff() {
        const latest = Math.max(...history.map((entry) => entry.version));
        const active = history.find((entry) => entry.active)?.version ?? 1;
        try {
            setDiff(await diffVersions(scheme, active, latest));
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "the diff could not be read");
        }
    }
    return (_jsxs("details", { className: "rounded-xl border border-rule bg-paper-raised p-5", children: [_jsx("summary", { className: "cursor-pointer font-display text-lg", children: "Admin: rules and versions" }), _jsxs("div", { className: "mt-3 flex flex-col gap-3", children: [_jsx("ul", { className: "text-sm", "data-testid": "admin-versions", children: history.map((entry) => (_jsxs("li", { className: "flex items-center gap-3 border-b border-rule py-1.5", children: [_jsxs("span", { className: "font-mono text-xs", children: ["v", entry.version] }), _jsxs("span", { className: "text-xs text-ink-soft", children: [entry.rule_count, " top-level rules"] }), entry.active ? (_jsx("span", { className: "rounded-full border border-paddy/40 bg-paddy-soft px-2 py-0.5 text-xs text-paddy", children: "active" })) : (_jsx("button", { type: "button", "data-testid": `admin-activate-${entry.version}`, className: "rounded border border-rule px-2 py-0.5 text-xs hover:bg-paper", onClick: () => void activate(entry.version), children: "activate" }))] }, entry.version))) }), _jsxs("div", { className: "flex gap-2", children: [_jsx("button", { type: "button", className: "rounded border border-rule px-2 py-1 text-xs", onClick: () => void showDiff(), children: "Compare active with latest" }), _jsx("button", { type: "button", className: "rounded border border-rule px-2 py-1 text-xs", onClick: () => void load(), children: "Reload" })] }), diff && (_jsx("pre", { "data-testid": "admin-diff", className: "max-h-40 overflow-auto rounded border border-rule p-2 font-mono text-xs", children: diff.length === 0 ? "no changes" : JSON.stringify(diff, null, 2) })), _jsx("textarea", { "data-testid": "admin-editor", className: "h-56 w-full rounded border border-rule bg-paper p-2 font-mono text-xs", value: editor, onChange: (event) => setEditor(event.target.value) }), _jsx("button", { type: "button", "data-testid": "admin-save", className: "self-start rounded-md bg-ink px-4 py-2 text-sm text-paper-raised", onClick: () => void save(), children: "Save as a new version" }), message && _jsx("p", { className: "text-sm text-paddy", children: message }), error && _jsx("p", { className: "text-sm text-vermilion", children: error })] })] }));
}
export default function EligibilityPage({ showAdmin = true }) {
    const [schemes, setSchemes] = useState([]);
    const [schemeId, setSchemeId] = useState("");
    const [mode, setMode] = useState("documents");
    const [files, setFiles] = useState([]);
    const [values, setValues] = useState({});
    const [documents, setDocuments] = useState(["marksheet", "income_certificate"]);
    const [result, setResult] = useState(null);
    const [duplicate, setDuplicate] = useState(null);
    const [error, setError] = useState(null);
    const [busy, setBusy] = useState(false);
    const active = useMemo(() => schemes.find((entry) => entry.scheme === schemeId), [schemes, schemeId]);
    async function loadSchemes() {
        try {
            const list = await fetchSchemes();
            setSchemes(list);
            // Use the live value, not the one captured when this call started: a slow
            // response must never overwrite a scheme the person already chose.
            setSchemeId((current) => current || list[0]?.scheme || "");
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "schemes could not be loaded");
        }
    }
    useEffect(() => {
        void loadSchemes();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);
    function typedValues() {
        const out = {};
        const numeric = new Set(["annual_income", "percentage", "age_on_cutoff", "year_of_passing"]);
        for (const [key, value] of Object.entries(values)) {
            if (value === "")
                continue;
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
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "the check failed");
        }
        finally {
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
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "the evaluation failed");
        }
        finally {
            setBusy(false);
        }
    }
    const fields = [
        ["annual_income", "Annual family income (Rs)"],
        ["percentage", "Marks (%)"],
        ["age_on_cutoff", "Age on 1 July"],
        ["state", "State of domicile"],
        ["category", "Category (SC, ST, OBC, EWS, GENERAL)"],
        ["gender", "Gender (M or F)"],
        ["course_level", "Course level (Class 12, UG, PG, Diploma)"],
        ["year_of_passing", "Year of passing"],
    ];
    return (_jsxs("section", { className: "flex flex-col gap-5", children: [_jsxs("div", { className: "rounded-xl border border-vermilion/40 bg-vermilion-soft/60 px-4 py-3 text-sm", children: [_jsx("strong", { children: "SAMPLE SCHEME \u2014 illustrative thresholds." }), " These numbers are not a real scholarship's rules. A person decides every application."] }), _jsxs("div", { className: "flex flex-wrap items-end gap-3", children: [_jsxs("label", { className: "flex flex-col gap-1 text-sm", children: [_jsx("span", { className: "text-xs uppercase tracking-wide text-ink-faint", children: "Scheme" }), _jsx("select", { "data-testid": "scheme-select", className: "rounded border border-rule bg-paper-raised px-3 py-2", value: schemeId, onChange: (event) => {
                                    setSchemeId(event.target.value);
                                    setResult(null);
                                }, children: schemes.map((entry) => (_jsxs("option", { value: entry.scheme, children: [entry.name, " (v", entry.active_version, ")"] }, entry.scheme))) })] }), _jsxs("div", { className: "flex overflow-hidden rounded border border-rule", children: [_jsx("button", { type: "button", "data-testid": "mode-documents", className: `px-3 py-2 text-sm ${mode === "documents" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`, onClick: () => {
                                    setMode("documents");
                                    // A self-reported estimate must not sit next to a document result.
                                    setResult(null);
                                    setDuplicate(null);
                                }, children: "Check my documents" }), _jsx("button", { type: "button", "data-testid": "mode-self", className: `px-3 py-2 text-sm ${mode === "self" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`, onClick: () => {
                                    setMode("self");
                                    setResult(null);
                                    setDuplicate(null);
                                }, children: "Quick estimate" })] })] }), mode === "documents" ? (_jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-5", children: [_jsx("h2", { className: "font-display text-lg", children: "Check against a scheme" }), _jsx("p", { className: "mt-1 text-sm text-ink-soft", children: "Send the marksheet, the income certificate and one identity document. Every value is read from the documents, and values agree across them." }), _jsx("input", { "data-testid": "application-files", type: "file", multiple: true, accept: "application/pdf,image/png,image/jpeg,image/tiff,image/webp", className: "mt-3 block text-sm", onChange: (event) => setFiles(Array.from(event.target.files ?? [])) }), _jsx("button", { type: "button", "data-testid": "evaluate-application", disabled: busy, className: "mt-3 rounded-md bg-ink px-4 py-2 text-sm text-paper-raised disabled:opacity-50", onClick: () => void runEvaluate(), children: busy ? "Reading the documents…" : "Check eligibility" }), files.length > 0 && (_jsx("ul", { className: "mt-2 text-xs text-ink-soft", children: files.map((file) => (_jsx("li", { children: file.name }, file.name))) }))] })) : (_jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-5", children: [_jsx("h2", { className: "font-display text-lg", children: "Quick estimate" }), _jsx("p", { className: "mt-1 text-sm text-ink-soft", children: "Type the values to see what a scheme would say. This is a self-reported estimate, not a document-based result." }), _jsx("div", { className: "mt-3 grid gap-3 sm:grid-cols-2", children: fields.map(([key, label]) => (_jsxs("label", { className: "flex flex-col gap-1 text-sm", children: [_jsx("span", { className: "text-xs uppercase tracking-wide text-ink-faint", children: label }), _jsx("input", { "data-testid": `self-${key}`, className: "rounded border border-rule bg-paper px-2 py-1.5", value: values[key] ?? "", onChange: (event) => setValues((current) => ({ ...current, [key]: event.target.value })) })] }, key))) }), _jsxs("fieldset", { className: "mt-3 text-sm", children: [_jsx("legend", { className: "text-xs uppercase tracking-wide text-ink-faint", children: "Documents I have" }), ["marksheet", "income_certificate", "aadhaar", "pan", "category_certificate"].map((doc) => (_jsxs("label", { className: "mr-3 inline-flex items-center gap-1", children: [_jsx("input", { type: "checkbox", checked: documents.includes(doc), onChange: (event) => setDocuments((current) => event.target.checked ? [...current, doc] : current.filter((item) => item !== doc)) }), doc.replace(/_/g, " ")] }, doc)))] }), _jsx("button", { type: "button", "data-testid": "run-self-check", disabled: busy, className: "mt-3 rounded-md bg-ink px-4 py-2 text-sm text-paper-raised disabled:opacity-50", onClick: () => void runSelfCheck(), children: busy ? "Checking…" : "Show the estimate" })] })), showAdmin && active && _jsx(AdminPanel, { scheme: active.scheme, onChanged: () => void loadSchemes() }), error && (_jsx("div", { role: "alert", className: "rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm", children: error })), duplicate && (_jsx("div", { role: "alert", "data-testid": "duplicate-message", className: "rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm", children: duplicate })), result && _jsx(ResultView, { evaluation: result.evaluation, application: result.application })] }));
}
