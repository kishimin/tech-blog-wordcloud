import { cpus } from "node:os";
import { fileURLToPath } from "node:url";
import type { PlaywrightTestConfig } from "@playwright/test";

// Not Vite's default port: another project's preview may already be listening there,
// and its pages must never be tested in place of this one.
const PORT = 47317;
const ORIGIN = `http://127.0.0.1:${String(PORT)}`;

// Half of the logical CPUs is Playwright's default, which the runners of CI keep. On a
// machine with many, so many pages reading the fonts at once from the one preview server
// held them up past the 15 seconds that a test waits.
const WORKERS = Math.min(8, Math.max(1, Math.floor(cpus().length / 2)));

// Only a type is imported from @playwright/test: the `paths` that acceptance/ needs lead
// this file to its CommonJS entry, whose named exports an ES module cannot import.
export default {
  testDir: "..",
  // Listed by name, because other runners own the other files of acceptance/ (ADR-0069).
  testMatch: [
    "**/acceptance/viewing-page.large.test.ts",
    "**/acceptance/admin-site.large.test.ts",
    "**/acceptance/redraw.large.test.ts",
  ],
  // acceptance/ is outside this workspace, so its imports are resolved by `paths`.
  tsconfig: fileURLToPath(new URL("tsconfig.json", import.meta.url)),
  outputDir: "reports/playwright",
  fullyParallel: true,
  forbidOnly: true,
  retries: 0,
  workers: WORKERS,
  reporter: "list",
  use: {
    baseURL: ORIGIN,
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: {
        browserName: "chromium",
        locale: "ja-JP",
        // The width of the design's desktop frame (docs/ui-design.md 0).
        viewport: { width: 1440, height: 1100 },
      },
    },
  ],
  webServer: {
    // Built here, so that a stale build is never what the tests see.
    command: `bun run build && bun run preview --host 127.0.0.1 --port ${String(PORT)} --strictPort`,
    url: ORIGIN,
    reuseExistingServer: false,
    timeout: 120_000,
  },
} satisfies PlaywrightTestConfig;
