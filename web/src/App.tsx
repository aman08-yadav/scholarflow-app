import { useEffect, useMemo, useRef, useState } from "react";
import WordOverlay from "./components/WordOverlay";
import { fetchHealth, runOcr, type DocumentResult, type Health } from "./lib/api";

const statusStyle: Record<DocumentResult["status"], string> = {
  EXTRACTED: "bg-paddy-soft text-paddy border-paddy/40",
  NEEDS_REVIEW: "bg-vermilion-soft text-vermilion border-vermilion/40",
  FAILED: "bg-vermilion-soft text-vermilion border-vermilion/60",
};

function HealthChip({ health, error }: { health: Health | null; error: string | null }) {
  if (error) {
    return (
      <span className="rounded-full border border-vermilion/40 bg-vermilion-soft px-3 py-1 text-xs text-vermilion">
        OCR service unreachable
      </span>
    );
  }
  if (!health) {
    return <span className="text-xs text-ink-faint">checking OCR service…</span>;
  }
  const ok = health.status === "ok";
  return (
    <span
      data-testid="health-chip"
      className={`rounded-full border px-3 py-1 text-xs ${
        ok ? "border-paddy/40 bg-paddy-soft text-paddy" : "border-vermilion/40 bg-vermilion-soft text-vermilion"
      }`}
    >
      {health.selected_engine} · {health.languages} · self-test {ok ? "passed" : "failed"}
    </span>
  );
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<DocumentResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showBoxes, setShowBoxes] = useState(true);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let cancelled = false;
    fetchHealth()
      .then((data) => {
        if (!cancelled) setHealth(data);
      })
      .catch((cause: unknown) => {
        if (!cancelled) setHealthError(cause instanceof Error ? cause.message : "unknown error");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const previewUrl = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const isPdf = file?.type === "application/pdf";
  const page = result?.pages[0];

  async function handleFile(next: File) {
    setFile(next);
    setResult(null);
    setError(null);
    setBusy(true);
    try {
      setResult(await runOcr(next));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "OCR failed for an unknown reason.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-6xl flex-col gap-8 px-5 py-8 sm:px-8">
      <header className="flex flex-wrap items-baseline justify-between gap-3 border-b border-rule pb-4">
        <div>
          <h1 className="font-display text-2xl tracking-tight">ScholarFlow</h1>
          <p className="text-sm text-ink-soft">OCR workbench — read a page, check the boxes.</p>
        </div>
        <HealthChip health={health} error={healthError} />
      </header>

      <main className="grid flex-1 gap-8 lg:grid-cols-[1.1fr_1fr]">
        <section className="flex flex-col gap-4">
          <div
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              const dropped = event.dataTransfer.files[0];
              if (dropped) void handleFile(dropped);
            }}
            className={`rounded-xl border-2 border-dashed p-6 transition-colors ${
              dragging ? "border-vermilion bg-vermilion-soft/40" : "border-rule bg-paper-raised"
            }`}
          >
            <input
              ref={inputRef}
              data-testid="file-input"
              type="file"
              accept="application/pdf,image/png,image/jpeg,image/tiff,image/webp"
              className="sr-only"
              onChange={(event) => {
                const chosen = event.target.files?.[0];
                if (chosen) void handleFile(chosen);
              }}
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="font-display text-lg">Drop a marksheet, ID or certificate</p>
                <p className="text-sm text-ink-soft">
                  PDF, JPG, PNG, TIFF or WEBP · up to{" "}
                  {health ? Math.round(health.limits.max_file_bytes / (1024 * 1024)) : 5} MB ·{" "}
                  {health ? health.limits.max_pages : 10} pages
                </p>
              </div>
              <button
                type="button"
                onClick={() => inputRef.current?.click()}
                className="rounded-md bg-ink px-4 py-2 text-sm font-medium text-paper-raised hover:bg-ink-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-vermilion"
              >
                Choose a file
              </button>
            </div>
          </div>

          {previewUrl && (
            <figure className="relative overflow-hidden rounded-xl border border-rule bg-paper-raised">
              {isPdf ? (
                <div className="flex h-64 items-center justify-center text-sm text-ink-soft">
                  PDF selected — word boxes are shown from the extracted coordinates.
                </div>
              ) : (
                <>
                  <img src={previewUrl} alt={`Uploaded page: ${file?.name ?? ""}`} className="block w-full" />
                  {page && (
                    <WordOverlay
                      words={page.words}
                      pageWidth={page.width}
                      pageHeight={page.height}
                      show={showBoxes}
                    />
                  )}
                </>
              )}
              <figcaption className="flex items-center justify-between gap-3 border-t border-rule px-3 py-2 text-xs text-ink-soft">
                <span className="truncate">{file?.name}</span>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={showBoxes}
                    onChange={(event) => setShowBoxes(event.target.checked)}
                  />
                  word boxes
                </label>
              </figcaption>
            </figure>
          )}
        </section>

        <section className="flex flex-col gap-4">
          {busy && (
            <div className="rounded-xl border border-rule bg-paper-raised p-6">
              <p className="font-display text-lg">Reading the page…</p>
              <p className="text-sm text-ink-soft">
                Preprocessing, then the engine. If the service was asleep it can take a moment to
                wake.
              </p>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-vermilion/50 bg-vermilion-soft p-4 text-sm"
            >
              <p className="font-medium text-vermilion">That file could not be read</p>
              <p className="mt-1 text-ink-soft">{error}</p>
            </div>
          )}

          {result && !busy && (
            <div className="flex flex-col gap-4" data-testid="result-panel">
              <div className="rounded-xl border border-rule bg-paper-raised p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    data-testid="status-chip"
                    className={`rounded-full border px-3 py-1 text-xs font-medium ${statusStyle[result.status]}`}
                  >
                    {result.status.replace("_", " ")}
                  </span>
                  <span className="rounded-full border border-rule px-3 py-1 text-xs text-ink-soft">
                    {result.engine}
                  </span>
                  <span className="rounded-full border border-rule px-3 py-1 text-xs text-ink-soft">
                    confidence {result.confidence.toFixed(1)}%
                  </span>
                  <span className="rounded-full border border-rule px-3 py-1 text-xs text-ink-soft">
                    {result.elapsed_ms} ms
                  </span>
                  {result.storage && (
                    <span
                      data-testid="storage-chip"
                      className="rounded-full border border-rule px-3 py-1 text-xs text-ink-soft"
                      title={`stored under ${result.storage.id}`}
                    >
                      stored · {(result.storage.bytes / 1024).toFixed(0)} KB ·{" "}
                      {result.storage.id.slice(0, 8)}
                    </span>
                  )}
                </div>

                {page && (
                  <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                    {[
                      ["blur", page.quality.blur.toFixed(0)],
                      ["brightness", page.quality.brightness.toFixed(0)],
                      ["skew", `${page.quality.skew_deg.toFixed(1)}°`],
                      ["quality", page.quality.score.toFixed(2)],
                    ].map(([label, value]) => (
                      <div key={label}>
                        <dt className="text-xs uppercase tracking-wide text-ink-faint">{label}</dt>
                        <dd className="font-mono text-ink">{value}</dd>
                      </div>
                    ))}
                  </dl>
                )}

                {result.guidance.length > 0 && (
                  <ul className="mt-4 space-y-1 border-t border-rule pt-3 text-sm text-ink-soft">
                    {result.guidance.map((line) => (
                      <li key={line}>— {line}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-xl border border-rule bg-paper-raised p-5">
                <h2 className="font-display text-lg">Text as read</h2>
                <pre
                  data-testid="result-text"
                  className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap font-mono text-xs leading-relaxed text-ink-soft"
                >
                  {result.text || "(no text returned)"}
                </pre>
              </div>

              {page && page.words.length > 0 && (
                <div className="rounded-xl border border-rule bg-paper-raised p-5">
                  <h2 className="font-display text-lg">
                    Words <span className="text-sm text-ink-faint">({page.words.length})</span>
                  </h2>
                  <ul
                    data-testid="word-list"
                    className="mt-3 flex max-h-64 flex-wrap gap-1.5 overflow-auto"
                  >
                    {page.words.slice(0, 400).map((word, index) => (
                      <li
                        key={`${index}-${word.text}`}
                        className="rounded border border-rule px-1.5 py-0.5 font-mono text-xs"
                        title={`${word.confidence.toFixed(1)}% · box ${word.x},${word.y} ${word.w}×${word.h}`}
                      >
                        {word.text}
                        <span className="ml-1 text-ink-faint">{word.confidence.toFixed(0)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {!result && !busy && !error && (
            <p className="text-sm text-ink-soft">
              Nothing uploaded yet. The result panel shows status, per-page quality, guidance and
              every word with its confidence.
            </p>
          )}
        </section>
      </main>

      <footer className="border-t border-rule pt-4 text-xs text-ink-soft">
        OCR reading a page is not proof the document is authentic. A person always makes the
        decision.
      </footer>
    </div>
  );
}
