import { readFile } from "node:fs/promises";
import { parseConfigFileTextToJson } from "typescript";
import { describe, expect, it } from "vitest";

const CONFIG = new URL("../../wrangler.jsonc", import.meta.url);

describe("web/wrangler.jsonc", () => {
  it("lets the Worker answer before the assets for the admin site and every API", async () => {
    const parsed: { config?: unknown; error?: unknown } =
      parseConfigFileTextToJson(CONFIG.href, await readFile(CONFIG, "utf8"));

    expect(parsed.error).toBeUndefined();
    // Read, not observed: a missing /api/* shows only once an asset lies below that path or
    // unknown paths are answered with a page, and then the API would silently be hidden.
    expect(parsed.config).toMatchObject({
      assets: { run_worker_first: ["/admin", "/admin/*", "/api/*"] },
    });
  });
});
