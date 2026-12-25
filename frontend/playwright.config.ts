import { createHash } from "node:crypto";

import { defineConfig, devices } from "@playwright/test";

// Every checkout has its own port (20000-29999, the same on each run), so a run never tests another worktree's app and
// worktrees can run browser tests side by side. PLAYWRIGHT_PORT overrides it.
const checkout = createHash("sha256")
  .update(import.meta.dirname)
  .digest()
  .readUInt32BE(0);
const port = Number(process.env.PLAYWRIGHT_PORT ?? 20_000 + (checkout % 10_000));
const baseURL = `http://localhost:${port}`;

export default defineConfig({
  testDir: "./e2e",
  // Several workers share the CPUs of one runner, so an app load can outlast the default 5s.
  expect: { timeout: 15_000 },
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  // Stop repeated matrix failures early on PRs; main/manual runs retain full diagnostics.
  maxFailures: process.env.CI && process.env.GITHUB_EVENT_NAME === "pull_request" ? 3 : undefined,
  workers: process.env.CI ? 4 : undefined,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL,
    trace: "on-first-retry",
  },
  projects: [
    {
      name: "setup",
      testMatch: /auth\.setup\.ts/,
    },
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
      testIgnore: [/\.authenticated\.spec\.ts/, /signage\.spec\.ts/, /public-offline\.spec\.ts/],
    },
    // Specs matching *.authenticated.spec.ts run pre-logged-in as the admin
    // dev-bypass user (see e2e/auth.setup.ts) instead of hitting the real
    // Keycloak login flow.
    {
      name: "chromium-admin",
      use: { ...devices["Desktop Chrome"], storageState: "e2e/.auth/admin.json" },
      testMatch: /\.authenticated\.spec\.ts/,
      dependencies: ["setup"],
    },
  ],
  webServer: {
    // Built once, a page load is a handful of static files; the dev server sends every module separately.
    command: `pnpm exec vite build -c vite.e2e.config.ts --mode development && pnpm exec vite preview -c vite.e2e.config.ts --no-open --port ${port} --strictPort`,
    url: baseURL,
    timeout: 120_000,
  },
});
