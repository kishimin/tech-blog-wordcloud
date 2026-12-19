import { SignJWT } from "jose";
import {
  afterAll,
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import { HarnessPool, RUN_URL, VALID_CLAIMS } from "./support/harness";
import type { Harness } from "./support/harness";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

const GITHUB_JWKS =
  "https://token.actions.githubusercontent.com/.well-known/jwks";

const NOW = "2026-03-10T18:00:00Z";

const pool = new HarnessPool();
let api: Harness;

// The entry reads the system clock, so the system clock is what the tests fix. It is fixed
// only after D1 has started, because Miniflare refuses a clock before its compatibility date.
beforeEach(async () => {
  api = await pool.start(NOW);
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

/**
 * The entry holds the keys it fetched for ten minutes, so each test loads its own copy of it,
 * and the order of the tests cannot decide what is fetched.
 */
async function loadEntry() {
  vi.resetModules();
  return (await import("../src/index")).default;
}

afterAll(async () => {
  await pool.dispose();
});

/** The only thing the entry is allowed to fetch is GitHub's key set, and here it is a stub. */
function stubGithubKeys(): string[] {
  const requested: string[] = [];
  vi.stubGlobal("fetch", (input: Request | URL | string) => {
    requested.push(
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.href
          : input.url,
    );
    return Promise.resolve(Response.json({ keys: [api.keys.jwk] }));
  });
  return requested;
}

describe("the production entry", () => {
  it("serves the public API with the bindings it is given", async () => {
    const entry = await loadEntry();

    const response = await entry.fetch(
      new Request("https://example.com/api/public/units"),
      { DB: api.db },
    );

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ units: [], analyzedAt: null });
  });

  it("verifies the token against the key set that GitHub publishes, by the system clock", async () => {
    const requested = stubGithubKeys();
    const entry = await loadEntry();
    const token = await api.token();

    const response = await entry.fetch(
      new Request("https://example.com/api/internal/analysis-config", {
        headers: { Authorization: `Bearer ${token}` },
      }),
      { DB: api.db },
    );

    expect(response.status).toBe(200);
    expect(requested).toEqual([GITHUB_JWKS]);
  });

  it("refuses a token that is already expired by the system clock", async () => {
    stubGithubKeys();
    const entry = await loadEntry();
    const token = await new SignJWT({ ...VALID_CLAIMS })
      .setProtectedHeader({ alg: "RS256", kid: "test-key" })
      .setExpirationTime(new Date(api.now.getTime() - 60_000))
      .sign(api.keys.trusted);

    const response = await entry.fetch(
      new Request("https://example.com/api/internal/analysis-config", {
        headers: { Authorization: `Bearer ${token}` },
      }),
      { DB: api.db },
    );

    expect(response.status).toBe(401);
  });

  it("refuses a request without a token before it asks GitHub for any key", async () => {
    const requested = stubGithubKeys();
    const entry = await loadEntry();

    const response = await entry.fetch(
      new Request("https://example.com/api/internal/analysis-config"),
      { DB: api.db },
    );

    expect(response.status).toBe(401);
    expect(requested).toEqual([]);
  });

  it("starts the daily run when the system clock passes 6:00 JST, and records that time", async () => {
    stubGithubKeys();
    const entry = await loadEntry();
    const claim = async () =>
      entry.fetch(
        new Request("https://example.com/api/internal/analysis-runs/claim", {
          method: "POST",
          headers: { Authorization: `Bearer ${await api.token()}` },
          body: JSON.stringify({ githubRunUrl: RUN_URL }),
        }),
        { DB: api.db },
      );

    // 3:00 JST: the daily run is not due yet.
    api.setTime("2026-03-10T18:00:00Z");
    vi.setSystemTime(api.now);
    const early = await claim();

    // 7:00 JST.
    api.setTime("2026-03-10T22:00:00Z");
    vi.setSystemTime(api.now);
    const due = await claim();

    expect(early.status).toBe(204);
    expect(due.status).toBe(200);
    expect(await due.json()).toEqual({ runId: 1, reasons: ["schedule"] });
    expect(await api.rows("SELECT requested_at FROM analysis_runs")).toEqual([
      { requested_at: "2026-03-10T22:00:00.000Z" },
    ]);
  });
});
