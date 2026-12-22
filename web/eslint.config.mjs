import comments from "@eslint-community/eslint-plugin-eslint-comments";
import js from "@eslint/js";
import { defineConfig } from "eslint/config";
import jsxA11y from "eslint-plugin-jsx-a11y";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default defineConfig(
  {
    ignores: [
      "**/node_modules/**",
      "**/coverage/**",
      // Written by `vite build` and by wrangler, and never committed (.gitignore), so there
      // is no source to check. They are left out of biome.json, which cannot hold comments,
      // for the same reason.
      "**/dist/**",
      "**/.wrangler/**",
      "**/reports/**",
      "**/.stryker-tmp/**",
      // Plain JavaScript is outside the TypeScript project that the type-aware rules read.
      "eslint.config.mjs",
    ],
  },
  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  tseslint.configs.stylisticTypeChecked,
  jsxA11y.flatConfigs.recommended,
  {
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    linterOptions: { reportUnusedDisableDirectives: "error" },
    plugins: {
      "@eslint-community/eslint-comments": comments,
      "react-hooks": reactHooks,
    },
    rules: {
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "error",
      // A suppression is allowed only with a reason after ` -- ` (docs/design.md 7.2).
      "@eslint-community/eslint-comments/require-description": "error",
      "@typescript-eslint/ban-ts-comment": [
        "error",
        {
          "ts-expect-error": { descriptionFormat: "^ -- \\S" },
        },
      ],
    },
  },
  {
    // The acceptance tests have no tsconfig.json of their own above them.
    files: ["acceptance/**/*.ts"],
    languageOptions: {
      parserOptions: { projectService: false, project: "./tsconfig.json" },
    },
  },
);
