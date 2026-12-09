export type IssueCode =
  | "BLURRY"
  | "TOO_DARK"
  | "OVEREXPOSED"
  | "LOW_CONTRAST"
  | "LOW_RESOLUTION"
  | "SKEWED"
  | "EDGES_CUT_OFF"
  | "NO_TEXT_FOUND"
  | "LOW_CONFIDENCE"
  | "PAGE_LIMIT"
  | "ROTATED"
  | "TIMEOUT"
  | "BLANK_PAGE";

export type Word = {
  text: string;
  confidence: number;
  x: number;
  y: number;
  w: number;
  h: number;
  page: number;
};

export type PageQuality = {
  blur: number;
  brightness: number;
  contrast: number;
  skew_deg: number;
  dpi_estimate: number;
  score: number;
  issues: IssueCode[];
};

export type PageResult = {
  index: number;
  text: string;
  confidence: number;
  engine: string;
  psm: number | null;
  width: number;
  height: number;
  elapsed_ms: number;
  warnings: IssueCode[];
  quality: PageQuality;
  words: Word[];
};

export type DocumentResult = {
  filename: string;
  mime: string;
  status: "EXTRACTED" | "NEEDS_REVIEW" | "FAILED";
  engine: string;
  page_count: number;
  text: string;
  confidence: number;
  elapsed_ms: number;
  issues: IssueCode[];
  guidance: string[];
  error: string | null;
  storage: StoredFile | null;
  pages: PageResult[];
};

export type StoredFile = {
  id: string;
  bytes: number;
  stored_at: number;
  deduplicated: boolean;
};

export type ApiError = {
  error: string;
  message: string;
  guidance: string | null;
};

// In development Vite proxies /api to the OCR service, so the browser stays
// same-origin. A deployment sets VITE_OCR_API to the service's public origin.
const base = (import.meta.env.VITE_OCR_API as string | undefined) ?? "/api";

export type Health = {
  status: string;
  selected_engine: string;
  languages: string;
  self_test: { ran: boolean; ok?: boolean; confidence?: number; elapsed_ms?: number };
  limits: { max_file_bytes: number; max_pages: number; timeout_seconds?: number };
};

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    throw new Error(`The service replied with non-JSON content (HTTP ${response.status}).`);
  }
}

export async function fetchHealth(): Promise<Health> {
  const response = await fetch(`${base}/health`);
  const data = (await readJson(response)) as Health;
  return data;
}

export async function runOcr(file: File): Promise<DocumentResult> {
  const body = new FormData();
  body.append("file", file);

  const response = await fetch(`${base}/ocr`, { method: "POST", body });
  const data = await readJson(response);

  if (!response.ok) {
    const error = data as ApiError;
    throw new Error(error.message ?? `OCR failed with HTTP ${response.status}.`);
  }
  return data as DocumentResult;
}
