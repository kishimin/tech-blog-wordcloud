import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    // The size is part of the file name (ADR-0004).
    include: ["*/tests/**/*.{small,medium}.test.{ts,tsx}"],
    coverage: {
      provider: "v8",
      include: ["*/src/**/*.{ts,tsx}"],
      reporter: ["text", "json-summary"],
      reportsDirectory: "coverage",
    },
  },
});
