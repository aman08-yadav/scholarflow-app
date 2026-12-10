// In development Vite proxies /api to the OCR service, so the browser stays
// same-origin. A deployment sets VITE_OCR_API to the service's public origin.
const base = import.meta.env.VITE_OCR_API ?? "/api";
async function readJson(response) {
    const text = await response.text();
    try {
        return JSON.parse(text);
    }
    catch {
        throw new Error(`The service replied with non-JSON content (HTTP ${response.status}).`);
    }
}
export async function fetchHealth() {
    const response = await fetch(`${base}/health`);
    const data = (await readJson(response));
    return data;
}
let authToken = null;
/** The login token for both roles. Every request carries it when set. */
export function setAuthToken(token) {
    authToken = token;
}
async function request(path, init) {
    const headers = new Headers(init?.headers);
    if (authToken)
        headers.set("Authorization", `Bearer ${authToken}`);
    const response = await fetch(`${base}${path}`, { ...init, headers });
    const data = await readJson(response);
    if (!response.ok) {
        const detail = data.detail;
        const message = data.message;
        throw new Error(detail ?? message ?? `Request failed with HTTP ${response.status}.`);
    }
    return data;
}
export async function fetchSchemes() {
    const data = await request("/schemes");
    return data.schemes;
}
export async function fetchSchemeDocument(schemeId) {
    return request(`/schemes/${schemeId}`);
}
export async function selfCheck(schemeId, values) {
    return request(`/schemes/${schemeId}/test-run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ values }),
    });
}
export async function evaluateApplication(schemeId, files, manual = {}, applicantRef = "") {
    const body = new FormData();
    body.append("scheme_id", schemeId);
    body.append("manual", JSON.stringify(manual));
    body.append("applicant_ref", applicantRef);
    for (const file of files)
        body.append("files", file);
    return request("/applications/evaluate", { method: "POST", body });
}
export async function login(username, password) {
    return request("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
    });
}
export async function registerAccount(username, password, displayName) {
    return request("/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password, display_name: displayName }),
    });
}
export async function logout() {
    await request("/auth/logout", { method: "POST" });
}
export async function fetchNotifications() {
    return request("/notifications");
}
export async function markNotificationRead(id) {
    await request(`/notifications/${id}/read`, { method: "POST" });
}
export async function markAllNotificationsRead() {
    await request("/notifications/read-all", { method: "POST" });
}
export async function fetchMyApplications() {
    const data = await request("/my/applications");
    return data.applications;
}
export async function fetchAdminApplications() {
    return request("/admin/applications");
}
export async function fetchApplicationDetail(id) {
    return request(`/applications/${id}`);
}
export async function decideApplication(applicationId, decision, reason) {
    const data = await request(`/admin/applications/${applicationId}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision, reason }),
    });
    return data.application;
}
export async function createSchemeVersion(schemeId, payload) {
    return request(`/schemes/${schemeId}/versions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
}
export async function activateVersion(schemeId, version) {
    await request(`/schemes/${schemeId}/activate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ version }),
    });
}
export async function diffVersions(schemeId, from, to) {
    const data = await request(`/schemes/${schemeId}/diff?from_version=${from}&to_version=${to}`);
    return data.changes;
}
export async function runOcr(file) {
    const body = new FormData();
    body.append("file", file);
    const response = await fetch(`${base}/ocr`, { method: "POST", body });
    const data = await readJson(response);
    if (!response.ok) {
        const error = data;
        throw new Error(error.message ?? `OCR failed with HTTP ${response.status}.`);
    }
    return data;
}
