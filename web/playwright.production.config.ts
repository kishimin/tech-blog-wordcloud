import { fileURLToPath } from "node:url";
import type { PlaywrightTestConfig } from "@playwright/test";

// Apart from playwright.config.ts, which CI runs for every pull request: these tests need the
// network and see what is published, not the change under review (docs/design.md 7.3).
export default {
  testDir: "e2e",
  testMatch: "**/*.large.test.ts",
  tsconfig: fileURLToPath(new URL("tsconfig.json", import.meta.url)),
  outputDir: "reports/playwright-production",
  forbidOnly: true,
  // A failure is worth a look, even when it does not come back.
  retries: 0,
  // The site is shared with its visitors.
  workers: 2,
  fullyParallel: true,
  timeout: 90_000,
  reporter: "list",
  use: {
    baseURL: "https://tech-blog-wordcloud.kishimin.workers.dev",
    trace: "retain-on-failure",
    actionTimeout: 15_000,
  },
  projects: [
    {
      name: "chromium",
      use: {
        browserName: "chromium",
        locale: "ja-JP",
        viewport: { width: 1440, height: 1100 },
      },
    },
  ],
} satisfies PlaywrightTestConfig;
