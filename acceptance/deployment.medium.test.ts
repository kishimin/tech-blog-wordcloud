/**
 * Acceptance test for Issue #9: a merge into main can be built and deployed by Workers Builds.
 *
 * Each `describe` is one acceptance criterion, numbered in the order of the Issue. Only what
 * can be observed by running it is here. The criteria about written values (3, 5, 6, 7 and
 * the ASSETS binding of 4) are checked in web/worker/tests/, where a value that rightly
 * changes can be changed with its test, and 8 is checked in review.
 *
 * The build and the local runtime are started by the first test that needs them, not in a
 * `beforeAll`: a failure there would hide which criteria are not met.
 */
import { existsSync } from "node:fs";
import { join } from "node:path";
import { afterAll, describe, expect, it, vi } from "vitest";
import {
  buildFromScratch,
  LocalSite,
  readRepositoryFile,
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

describe("4. the built site gives the admin site to nobody without a JWT", () => {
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
