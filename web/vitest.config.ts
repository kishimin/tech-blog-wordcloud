import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const installed = (name: string): string =>
  fileURLToPath(new URL(`node_modules/${name}`, import.meta.url));

export default defineConfig({
  resolve: {
    // acceptance/ is outside this workspace, so its imports do not find node_modules.
    alias: {
      jose: installed("jose"),
      miniflare: installed("miniflare"),
      typescript: installed("typescript"),
    },
  },
  test: {
    // A size suffix (ADR-0004) is not required to be collected: a test that lacks it
    // must still run, or its failure would go unnoticed.
    include: [
      "*/{src,tests}/**/*.{test,spec}.{ts,tsx}",
      // Listed by name, because other runners own the other files there (ADR-0069).
      "../acceptance/worker-api.medium.test.ts",
      "../acceptance/admin-api.medium.test.ts",
      "../acceptance/deployment.medium.test.ts",
    ],
    coverage: {
      provider: "v8",
      include: ["*/src/**/*.{ts,tsx}"],
      reporter: ["text", "json-summary"],
      reportsDirectory: "coverage",
    },
  },
});
