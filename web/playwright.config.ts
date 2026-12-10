import { defineConfig } from "@playwright/test";

// Runs against a real service. Set LIVE_URL to the tunnel address to prove the
// gate on the public URL instead of localhost.
const liveURL = process.env.LIVE_URL;

export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  // One worker: the specs share one backend and one applicant account.
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: liveURL ?? "http://127.0.0.1:5173",
    // This machine does not trust the quick-tunnel certificate chain (a local
    // TLS inspector), so the public run ignores certificate errors. Localhost
    // runs keep full checking.
    ignoreHTTPSErrors: Boolean(liveURL),
    screenshot: "only-on-failure",
    trace: "off",
  },
});
