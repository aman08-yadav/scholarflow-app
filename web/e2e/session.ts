import type { Page } from "@playwright/test";

/** Sends a login through the real API and seeds the browser session. */
export async function loginAs(page: Page, username: string, password: string) {
  const baseURL = process.env.LIVE_URL ?? "http://127.0.0.1:5173";
  const response = await page.request.post(`${baseURL}/api/auth/login`, {
    data: { username, password },
  });
  if (!response.ok()) throw new Error(`login failed: ${response.status()} ${await response.text()}`);
  const session = await response.json();
  await page.addInitScript(
    (value: { token: string; user: unknown }) => {
      window.localStorage.setItem("sf-session", JSON.stringify(value));
    },
    session,
  );
  return session as { token: string; user: { username: string; role: string } };
}
