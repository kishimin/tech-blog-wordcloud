import { readdir } from "node:fs/promises";
import { join } from "node:path";
import { parseEnv } from "node:util";
import { describe, expect, it } from "vitest";
import {
  isIgnoredByGit,
  readDesignValue,
  readRepositoryFile,
  ROOT,
} from "./support/repository";

describe("the settings for a Worker on this machine", () => {
  it.each(["ACCESS_TEAM_DOMAIN", "ACCESS_AUD"])(
    "have an example of %s that is not the production value",
    async (name) => {
      const example = parseEnv(
        await readRepositoryFile("web/.dev.vars.example"),
      );
      expect(example[name] ?? "", `the example of ${name}`).not.toBe("");
      expect(example[name]).not.toBe(await readDesignValue("8", name));
    },
  );

  it("stay out of Git", () => {
    // True also means that it is not tracked: Git does not ignore a tracked file.
    expect(isIgnoredByGit("web/.dev.vars")).toBe(true);
  });

  it("have an example that Git keeps", () => {
    // By the patterns alone, or a tracked example would pass although a pattern covers it.
    expect(isIgnoredByGit("web/.dev.vars.example", "--no-index")).toBe(false);
  });
});

describe("a Cloudflare API token", () => {
  const API_TOKEN = /CLOUDFLARE_API_TOKEN|CF_API_TOKEN|apiToken/i;

  it("is referred to nowhere in .github/", async () => {
    const entries = await readdir(join(ROOT, ".github"), {
      recursive: true,
      withFileTypes: true,
    });
    const files = entries.filter((entry) => entry.isFile());
    expect(files).not.toEqual([]);
    for (const file of files) {
      const path = join(file.parentPath, file.name).slice(ROOT.length);
      expect(await readRepositoryFile(path), path).not.toMatch(API_TOKEN);
    }
  });

  it.each(["web/wrangler.jsonc", "web/package.json", "web/.dev.vars.example"])(
    "is not referred to in %s",
    async (path) => {
      expect(await readRepositoryFile(path)).not.toMatch(API_TOKEN);
    },
  );
});
