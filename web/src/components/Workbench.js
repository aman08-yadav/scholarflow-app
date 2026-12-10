import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useEffect, useMemo, useRef, useState } from "react";
import WordOverlay from "./WordOverlay";
import { fetchHealth, runOcr } from "../lib/api";
const statusStyle = {
    EXTRACTED: "bg-paddy-soft text-paddy border-paddy/40",
    NEEDS_REVIEW: "bg-vermilion-soft text-vermilion border-vermilion/40",
    FAILED: "bg-vermilion-soft text-vermilion border-vermilion/60",
};
function HealthChip({ health, error }) {
    if (error) {
        return (_jsx("span", { className: "rounded-full border border-vermilion/40 bg-vermilion-soft px-3 py-1 text-xs text-vermilion", children: "OCR service unreachable" }));
    }
    if (!health) {
        return _jsx("span", { className: "text-xs text-ink-faint", children: "checking OCR service\u2026" });
    }
    const ok = health.status === "ok";
    return (_jsxs("span", { "data-testid": "health-chip", className: `rounded-full border px-3 py-1 text-xs ${ok ? "border-paddy/40 bg-paddy-soft text-paddy" : "border-vermilion/40 bg-vermilion-soft text-vermilion"}`, children: [health.selected_engine, " \u00B7 ", health.languages, " \u00B7 self-test ", ok ? "passed" : "failed"] }));
}
export default function Workbench() {
    const [health, setHealth] = useState(null);
    const [healthError, setHealthError] = useState(null);
    const [file, setFile] = useState(null);
    const [result, setResult] = useState(null);
    const [error, setError] = useState(null);
    const [busy, setBusy] = useState(false);
    const [showBoxes, setShowBoxes] = useState(true);
    const [dragging, setDragging] = useState(false);
    const inputRef = useRef(null);
    useEffect(() => {
        let cancelled = false;
        fetchHealth()
            .then((data) => {
            if (!cancelled)
                setHealth(data);
        })
            .catch((cause) => {
            if (!cancelled)
                setHealthError(cause instanceof Error ? cause.message : "unknown error");
        });
        return () => {
            cancelled = true;
        };
    }, []);
    const previewUrl = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
    useEffect(() => {
        return () => {
            if (previewUrl)
                URL.revokeObjectURL(previewUrl);
        };
    }, [previewUrl]);
    const isPdf = file?.type === "application/pdf";
    const page = result?.pages[0];
    async function handleFile(next) {
        setFile(next);
        setResult(null);
        setError(null);
        setBusy(true);
        try {
            setResult(await runOcr(next));
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "OCR failed for an unknown reason.");
        }
        finally {
            setBusy(false);
        }
    }
    return (_jsxs("section", { className: "flex flex-col gap-4", children: [_jsxs("div", { className: "flex flex-wrap items-baseline justify-between gap-3", children: [_jsxs("div", { children: [_jsx("h2", { className: "font-display text-xl", children: "OCR workbench" }), _jsx("p", { className: "text-sm text-ink-soft", children: "Read one page and see every word with its confidence." })] }), _jsx(HealthChip, { health: health, error: healthError })] }), _jsxs("div", { className: "grid gap-8 lg:grid-cols-[1.1fr_1fr]", children: [_jsxs("div", { className: "flex flex-col gap-4", children: [_jsxs("div", { onDragOver: (event) => {
                                    event.preventDefault();
                                    setDragging(true);
                                }, onDragLeave: () => setDragging(false), onDrop: (event) => {
                                    event.preventDefault();
                                    setDragging(false);
                                    const dropped = event.dataTransfer.files[0];
                                    if (dropped)
                                        void handleFile(dropped);
                                }, className: `rounded-xl border-2 border-dashed p-6 transition-colors ${dragging ? "border-vermilion bg-vermilion-soft/40" : "border-rule bg-paper-raised"}`, children: [_jsx("input", { ref: inputRef, "data-testid": "file-input", type: "file", accept: "application/pdf,image/png,image/jpeg,image/tiff,image/webp", className: "sr-only", onChange: (event) => {
                                            const chosen = event.target.files?.[0];
                                            if (chosen)
                                                void handleFile(chosen);
                                        } }), _jsxs("div", { className: "flex flex-wrap items-center justify-between gap-3", children: [_jsxs("div", { children: [_jsx("p", { className: "font-display text-lg", children: "Drop a marksheet, ID or certificate" }), _jsxs("p", { className: "text-sm text-ink-soft", children: ["PDF, JPG, PNG, TIFF or WEBP \u00B7 up to", " ", health ? Math.round(health.limits.max_file_bytes / (1024 * 1024)) : 5, " MB \u00B7", " ", health ? health.limits.max_pages : 10, " pages"] })] }), _jsx("button", { type: "button", onClick: () => inputRef.current?.click(), className: "rounded-md bg-ink px-4 py-2 text-sm font-medium text-paper-raised hover:bg-ink-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-vermilion", children: "Choose a file" })] })] }), previewUrl && (_jsxs("figure", { className: "relative overflow-hidden rounded-xl border border-rule bg-paper-raised", children: [isPdf ? (_jsx("div", { className: "flex h-64 items-center justify-center text-sm text-ink-soft", children: "PDF selected \u2014 word boxes are shown from the extracted coordinates." })) : (_jsxs(_Fragment, { children: [_jsx("img", { src: previewUrl, alt: `Uploaded page: ${file?.name ?? ""}`, className: "block w-full" }), page && (_jsx(WordOverlay, { words: page.words, pageWidth: page.width, pageHeight: page.height, show: showBoxes }))] })), _jsxs("figcaption", { className: "flex items-center justify-between gap-3 border-t border-rule px-3 py-2 text-xs text-ink-soft", children: [_jsx("span", { className: "truncate", children: file?.name }), _jsxs("label", { className: "flex items-center gap-2", children: [_jsx("input", { type: "checkbox", checked: showBoxes, onChange: (event) => setShowBoxes(event.target.checked) }), "word boxes"] })] })] }))] }), _jsxs("div", { className: "flex flex-col gap-4", children: [busy && (_jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-6", children: [_jsx("p", { className: "font-display text-lg", children: "Reading the page\u2026" }), _jsx("p", { className: "text-sm text-ink-soft", children: "Preprocessing, then the engine. If the service was asleep it can take a moment to wake." })] })), error && (_jsxs("div", { role: "alert", className: "rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm", children: [_jsx("p", { className: "font-medium text-vermilion", children: "That file could not be read" }), _jsx("p", { className: "mt-1 text-ink-soft", children: error })] })), result && !busy && (_jsxs("div", { className: "flex flex-col gap-4", "data-testid": "result-panel", children: [_jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-5", children: [_jsxs("div", { className: "flex flex-wrap items-center gap-2", children: [_jsx("span", { "data-testid": "status-chip", className: `rounded-full border px-3 py-1 text-xs font-medium ${statusStyle[result.status]}`, children: result.status.replace("_", " ") }), _jsx("span", { className: "rounded-full border border-rule px-3 py-1 text-xs text-ink-soft", children: result.engine }), _jsxs("span", { className: "rounded-full border border-rule px-3 py-1 text-xs text-ink-soft", children: ["confidence ", result.confidence.toFixed(1), "%"] }), _jsxs("span", { className: "rounded-full border border-rule px-3 py-1 text-xs text-ink-soft", children: [result.elapsed_ms, " ms"] }), result.storage && (_jsxs("span", { "data-testid": "storage-chip", className: "rounded-full border border-rule px-3 py-1 text-xs text-ink-soft", title: `stored under ${result.storage.id}`, children: ["stored \u00B7 ", (result.storage.bytes / 1024).toFixed(0), " KB \u00B7", " ", result.storage.id.slice(0, 8)] }))] }), page && (_jsx("dl", { className: "mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4", children: [
                                                    ["blur", page.quality.blur.toFixed(0)],
                                                    ["brightness", page.quality.brightness.toFixed(0)],
                                                    ["skew", `${page.quality.skew_deg.toFixed(1)}°`],
                                                    ["quality", page.quality.score.toFixed(2)],
                                                ].map(([label, value]) => (_jsxs("div", { children: [_jsx("dt", { className: "text-xs uppercase tracking-wide text-ink-faint", children: label }), _jsx("dd", { className: "font-mono text-ink", children: value })] }, label))) })), result.guidance.length > 0 && (_jsx("ul", { className: "mt-4 space-y-1 border-t border-rule pt-3 text-sm text-ink-soft", children: result.guidance.map((line) => (_jsxs("li", { children: ["\u2014 ", line] }, line))) }))] }), _jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-5", children: [_jsx("h2", { className: "font-display text-lg", children: "Text as read" }), _jsx("pre", { "data-testid": "result-text", className: "mt-2 max-h-72 overflow-auto whitespace-pre-wrap font-mono text-xs leading-relaxed text-ink-soft", children: result.text || "(no text returned)" })] }), page && page.words.length > 0 && (_jsxs("div", { className: "rounded-xl border border-rule bg-paper-raised p-5", children: [_jsxs("h2", { className: "font-display text-lg", children: ["Words ", _jsxs("span", { className: "text-sm text-ink-faint", children: ["(", page.words.length, ")"] })] }), _jsx("ul", { "data-testid": "word-list", className: "mt-3 flex max-h-64 flex-wrap gap-1.5 overflow-auto", children: page.words.slice(0, 400).map((word, index) => (_jsxs("li", { className: "rounded border border-rule px-1.5 py-0.5 font-mono text-xs", title: `${word.confidence.toFixed(1)}% · box ${word.x},${word.y} ${word.w}×${word.h}`, children: [word.text, _jsx("span", { className: "ml-1 text-ink-faint", children: word.confidence.toFixed(0) })] }, `${index}-${word.text}`))) })] }))] })), !result && !busy && !error && (_jsx("p", { className: "text-sm text-ink-soft", children: "Nothing uploaded yet. The result panel shows status, per-page quality, guidance and every word with its confidence." }))] })] })] }));
}
