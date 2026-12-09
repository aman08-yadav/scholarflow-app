import { defineConfig } from "@playwright/test";

// Runs against a real service. Set LIVE_URL to the tunnel address to prove the
// gate on the public URL instead of localhost.
export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  // One worker: the specs share one backend and one applicant account.
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.LIVE_URL ?? "http://127.0.0.1:5173",
    screenshot: "only-on-failure",
    trace: "off",
  },
});
