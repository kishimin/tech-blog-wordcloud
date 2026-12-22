/**
 * Acceptance test for Issue #9: a merge into main can be built and deployed by Workers Builds.
 *
 * Each `describe` is one acceptance criterion, numbered in the order of the Issue. The build
 * and the local runtime are started by the first test that needs them, not in a `beforeAll`:
 * a failure there would hide which criteria are not met.
 */
import { existsSync } from "node:fs";
import { readdir } from "node:fs/promises";
import { join, resolve } from "node:path";
import { parseEnv } from "node:util";
import { afterAll, describe, expect, it, vi } from "vitest";
import {
  buildFromScratch,
  gitExitCode,
  LocalSite,
  readDesignSection,
  readDesignValue,
  readRepositoryFile,
  readWranglerConfig,
  ROOT,
  runDeployCommand,
  WEB,
} from "./deployment_support";
import type { CommandResult } from "./deployment_support";

// The first test of a criterion may have to wait for the build and for the runtime.
vi.setConfig({ testTimeout: 300_000, hookTimeout: 60_000 });

const VIEWING_PAGE = "app/dist/index.html";
const ADMIN_PAGE = "app/dist/admin/index.html";
const WORKER = "worker/dist/index.js";

let buildResult: Promise<CommandResult> | undefined;
/** Built once: every criterion looks at the same output. */
const build = (): Promise<CommandResult> =>
  (buildResult ??= buildFromScratch());

let startedSite: Promise<LocalSite> | undefined;
async function startBuiltSite(): Promise<LocalSite> {
  const { code, output } = await build();
  if (code !== 0) {
    throw new Error(`the build failed\n${output}`);
  }
  return LocalSite.start();
}
const builtSite = (): Promise<LocalSite> => (startedSite ??= startBuiltSite());

afterAll(async () => {
  // A site that did not start has already been stopped, and its tests have failed.
  const site = await startedSite?.catch(() => undefined);
  await site?.stop();
});

describe("1. the build command builds both pages and the Worker", () => {
  it("ends with exit code 0", async () => {
    const { code, output } = await build();
    expect(code, output).toBe(0);
  });

  it.each([VIEWING_PAGE, ADMIN_PAGE, WORKER])("makes %s", async (path) => {
    await build();
    expect(existsSync(join(WEB, path)), `web/${path} exists`).toBe(true);
  });
});

describe("2. the deploy command does not deploy when the migrations fail", () => {
  const stepOf = (call: string): string => {
    if (/^wrangler d1 migrations apply DB\b.* --remote\b/.test(call)) {
      return "apply the migrations";
    }
    return /^wrangler deploy\b(?!.*--dry-run)/.test(call) ? "deploy" : call;
  };

  it("ends with another exit code than 0 before the deployment", async () => {
    const { code, calls, output } = await runDeployCommand({
      migrationsExitCode: 1,
    });
    expect(calls.map(stepOf), output).toEqual(["apply the migrations"]);
    expect(code).toEqual(expect.any(Number));
    expect(code).not.toBe(0);
  });

  it("deploys after the migrations when they succeed", async () => {
    const { code, calls, output } = await runDeployCommand({
      migrationsExitCode: 0,
    });
    expect(calls.map(stepOf), output).toEqual([
      "apply the migrations",
      "deploy",
    ]);
    expect(code).toBe(0);
  });
});

describe("3. the default environment names the Worker, its database and its addresses", () => {
  it("is named tech-blog-wordcloud", async () => {
    expect(await readWranglerConfig()).toMatchObject({
      name: "tech-blog-wordcloud",
    });
  });

  it("binds the one production database of docs/design.md 3.1", async () => {
    const database = {
      binding: await readDesignValue("3.1", "binding"),
      database_name: await readDesignValue("3.1", "database_name"),
      database_id: await readDesignValue("3.1", "database_id"),
    };
    expect(await readWranglerConfig()).toMatchObject({
      d1_databases: [database],
    });
  });

  it("is served on workers.dev and has no preview addresses", async () => {
    // Read as written: a default that changes must not open an address outside Access.
    expect(await readWranglerConfig()).toMatchObject({
      workers_dev: true,
      preview_urls: false,
    });
  });
});

describe("4. the built site gives the admin site to nobody without a JWT", () => {
  it("binds app/dist as ASSETS", async () => {
    // Read, not observed: only a request with a valid JWT would show a wrong binding.
    const { assets } = await readWranglerConfig();
    expect(assets).toMatchObject({ binding: "ASSETS" });
    expect(assets).toHaveProperty("directory", expect.any(String));
    const directory =
      typeof assets === "object" && assets !== null && "directory" in assets
        ? String(assets.directory)
        : "";
    expect(resolve(WEB, directory)).toBe(resolve(WEB, "app/dist"));
  });

  it("serves the viewing page at /", async () => {
    const reply = await (await builtSite()).get("/");
    expect(reply.status).toBe(200);
    expect(reply.contentType).toContain("text/html");
    // Unchanged, which is also what lets the admin page be recognised by its content below.
    expect(reply.body).toBe(await readRepositoryFile(`web/${VIEWING_PAGE}`));
  });

  it.each(["/admin", "/admin/", "/admin/index.html", "/api/admin/settings"])(
    "refuses %s with 403",
    async (path) => {
      expect((await (await builtSite()).get(path)).status).toBe(403);
    },
  );

  it.each([
    "/%61dmin/",
    "/%61dmin/index.html",
    "/admin%2Findex.html",
    "//admin/",
  ])("does not give the admin page for %s", async (path) => {
    const replies = await (await builtSite()).follow(path);
    const adminPage = (await readRepositoryFile(`web/${ADMIN_PAGE}`)).trim();
    expect(adminPage).toContain("<html");
    for (const { body } of replies) {
      expect(body).not.toContain(adminPage);
    }
  });

  it("answers an unknown path below /api/ with the Worker's JSON 404", async () => {
    const reply = await (await builtSite()).get("/api/no-such-path");
    expect(reply.status).toBe(404);
    expect(reply.contentType).toContain("application/json");
    expect(JSON.parse(reply.body)).toMatchObject({
      error: { code: "not_found" },
    });
  });
});

const ACCESS_SETTINGS = ["ACCESS_TEAM_DOMAIN", "ACCESS_AUD"];

describe("5. the default environment holds only the production Access settings", () => {
  it("has the two values of docs/design.md 8 and no other", async () => {
    const production = Object.fromEntries(
      await Promise.all(
        ACCESS_SETTINGS.map(
          async (name): Promise<[string, string]> => [
            name,
            await readDesignValue("8", name),
          ],
        ),
      ),
    );
    const { vars } = await readWranglerConfig();
    expect(vars).toEqual(production);
  });
});

describe("6. the development settings are shown by an example and stay out of Git", () => {
  it.each(ACCESS_SETTINGS)(
    "gives an %s that is not the production one",
    async (name) => {
      const example = parseEnv(
        await readRepositoryFile("web/.dev.vars.example"),
      );
      expect(example[name] ?? "", `the example of ${name}`).not.toBe("");
      expect(example[name]).not.toBe(await readDesignValue("8", name));
    },
  );

  it("ignores web/.dev.vars", () => {
    // 0 also means that it is not tracked: Git does not ignore a tracked file.
    expect(gitExitCode(["check-ignore", "--quiet", "web/.dev.vars"])).toBe(0);
  });

  it("does not ignore web/.dev.vars.example", () => {
    // By the patterns alone, or a tracked example would pass although a pattern covers it.
    const args = ["check-ignore", "--quiet", "--no-index"];
    expect(gitExitCode([...args, "web/.dev.vars.example"])).toBe(1);
  });
});

describe("7. nothing refers to a Cloudflare API token", () => {
  const API_TOKEN = /CLOUDFLARE_API_TOKEN|CF_API_TOKEN|apiToken/i;

  it("has none in .github/", async () => {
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
    "has none in %s",
    async (path) => {
      expect(await readRepositoryFile(path)).not.toMatch(API_TOKEN);
    },
  );
});

describe("8. docs/design.md 8.1 records the D1 permission of the build token", () => {
  it("says that it is missing, and where and when that was checked", async () => {
    const section = await readDesignSection("8.1");
    expect(section).toMatch(/D1 の編集権限は(?:\*\*)?無い/);
    expect(section).toMatch(
      /\d{4}-\d{2}-\d{2} に\[公式文書\]\(https:\/\/developers\.cloudflare\.com\/[^)]+\)で確認/,
    );
  });

  it("says that #10 adds it", async () => {
    expect(await readDesignSection("8.1")).toMatch(
      /#10 [^。]*D1 の「編集」を足す/,
    );
  });
});
