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

export type RuleResult = {
  rule_id: string;
  description: string;
  field: string;
  source_doc: string | null;
  expected: string;
  severity: "HARD" | "SOFT";
  weight: number;
  result: "PASS" | "FAIL" | "UNKNOWN";
  value: unknown;
  value_source: string | null;
  confidence: number | null;
  verification: string;
  reason: string;
  delta: string | null;
  missing_documents?: string[];
};

export type Evaluation = {
  scheme: { scheme: string; name: string; version: number; label: string };
  outcome: string;
  score: number;
  consistency: {
    passed: boolean;
    status: string;
    name_score: number | null;
    dob_match: boolean | null;
    threshold: number;
    issues: string[];
  };
  rules: RuleResult[];
  what_would_change: string[];
  disclaimer: string;
  self_reported?: boolean;
  confidence_thresholds: { min_field_confidence: number; decisive_confidence: number };
};

export type SchemeSummary = {
  scheme: string;
  name: string;
  label: string;
  active_version: number;
  latest_version: number;
  versions: number[];
  top_level_rules: number;
};

export type SchemeDocument = {
  scheme: string;
  name: string;
  version: number;
  label: string;
  notes: string;
  rules: unknown[];
};

let authToken: string | null = null;

/** The login token for both roles. Every request carries it when set. */
export function setAuthToken(token: string | null): void {
  authToken = token;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (authToken) headers.set("Authorization", `Bearer ${authToken}`);
  const response = await fetch(`${base}${path}`, { ...init, headers });
  const data = await readJson(response);
  if (!response.ok) {
    const detail = (data as { detail?: string; message?: string }).detail;
    const message = (data as { message?: string }).message;
    throw new Error(detail ?? message ?? `Request failed with HTTP ${response.status}.`);
  }
  return data as T;
}

export async function fetchSchemes(): Promise<SchemeSummary[]> {
  const data = await request<{ schemes: SchemeSummary[] }>("/schemes");
  return data.schemes;
}

export async function fetchSchemeDocument(schemeId: string): Promise<{
  scheme: SchemeDocument;
  history: { version: number; active: boolean; rule_count: number; created_at: number }[];
}> {
  return request(`/schemes/${schemeId}`);
}

export async function selfCheck(
  schemeId: string,
  values: Record<string, unknown>,
): Promise<Evaluation> {
  return request<Evaluation>(`/schemes/${schemeId}/test-run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ values }),
  });
}

export type ApplicationResponse = {
  application_id: string;
  duplicate: boolean;
  outcome?: string;
  message?: string;
  report_url?: string;
  evaluation?: Evaluation;
};

export async function evaluateApplication(
  schemeId: string,
  files: File[],
  manual: Record<string, unknown> = {},
  applicantRef = "",
): Promise<ApplicationResponse> {
  const body = new FormData();
  body.append("scheme_id", schemeId);
  body.append("manual", JSON.stringify(manual));
  body.append("applicant_ref", applicantRef);
  for (const file of files) body.append("files", file);
  return request<ApplicationResponse>("/applications/evaluate", { method: "POST", body });
}

export type Role = "applicant" | "admin";

export type SessionUser = {
  username: string;
  role: Role;
  display_name: string;
};

export type Session = { token: string; user: SessionUser };

export async function login(username: string, password: string): Promise<Session> {
  return request<Session>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
}

export async function registerAccount(
  username: string,
  password: string,
  displayName: string,
): Promise<Session> {
  return request<Session>("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password, display_name: displayName }),
  });
}

export async function logout(): Promise<void> {
  await request("/auth/logout", { method: "POST" });
}

export type Notification = {
  id: string;
  title: string;
  body: string;
  kind: string;
  application_id: string | null;
  created_at: number;
  read: boolean;
};

export async function fetchNotifications(): Promise<{ unread: number; notifications: Notification[] }> {
  return request("/notifications");
}

export async function markNotificationRead(id: string): Promise<void> {
  await request(`/notifications/${id}/read`, { method: "POST" });
}

export async function markAllNotificationsRead(): Promise<void> {
  await request("/notifications/read-all", { method: "POST" });
}

export type ApplicationStatus = "PENDING" | "APPROVED" | "REJECTED" | "NEEDS_DOCUMENTS";

export type ApplicationSummary = {
  id: string;
  scheme: string;
  scheme_name: string;
  scheme_version: number;
  outcome: string;
  status: ApplicationStatus;
  owner: string | null;
  created_at: number;
  decided_at: number | null;
  decision: { decision: ApplicationStatus; reason: string; admin: string; at: number } | null;
  report_url: string;
};

export async function fetchMyApplications(): Promise<ApplicationSummary[]> {
  const data = await request<{ applications: ApplicationSummary[] }>("/my/applications");
  return data.applications;
}

export async function fetchAdminApplications(): Promise<{
  applications: ApplicationSummary[];
  pending: number;
}> {
  return request("/admin/applications");
}

export type ApplicationDetail = {
  id: string;
  scheme_name: string;
  outcome: string;
  status: ApplicationStatus;
  owner: string | null;
  applicant_name: string | null;
  evaluation: Evaluation;
};

export async function fetchApplicationDetail(id: string): Promise<ApplicationDetail> {
  return request<ApplicationDetail>(`/applications/${id}`);
}

export async function decideApplication(
  applicationId: string,
  decision: ApplicationStatus,
  reason: string,
): Promise<ApplicationSummary> {
  const data = await request<{ application: ApplicationSummary }>(
    `/admin/applications/${applicationId}/decision`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, reason }),
    },
  );
  return data.application;
}

export async function createSchemeVersion(
  schemeId: string,
  payload: Record<string, unknown>,
): Promise<{ version: number }> {
  return request(`/schemes/${schemeId}/versions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function activateVersion(schemeId: string, version: number): Promise<void> {
  await request(`/schemes/${schemeId}/activate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ version }),
  });
}

export type SchemeDiff = {
  rule_id: string;
  change: "added" | "removed" | "changed";
  fields?: string[];
  before?: unknown;
  after?: unknown;
};

export async function diffVersions(
  schemeId: string,
  from: number,
  to: number,
): Promise<SchemeDiff[]> {
  const data = await request<{ changes: SchemeDiff[] }>(
    `/schemes/${schemeId}/diff?from_version=${from}&to_version=${to}`,
  );
  return data.changes;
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
