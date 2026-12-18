import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    // A size suffix (ADR-0004) is not required to be collected: a test that lacks it
    // must still run, or its failure would go unnoticed.
    include: ["*/{src,tests}/**/*.{test,spec}.{ts,tsx}"],
    coverage: {
      provider: "v8",
      include: ["*/src/**/*.{ts,tsx}"],
      reporter: ["text", "json-summary"],
      reportsDirectory: "coverage",
    },
  },
});
