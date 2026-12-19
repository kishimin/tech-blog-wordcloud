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
import entry from "../src/index";
import { HarnessPool, VALID_CLAIMS } from "./support/harness";
import type { Harness } from "./support/harness";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

const GITHUB_JWKS =
  "https://token.actions.githubusercontent.com/.well-known/jwks";

const pool = new HarnessPool();
let api: Harness;

beforeEach(async () => {
  api = await pool.start(new Date().toISOString());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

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
    const response = await entry.fetch(
      new Request("https://example.com/api/public/units"),
      { DB: api.db },
    );

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ units: [], analyzedAt: null });
  });

  it("verifies the token against the key set that GitHub publishes, by the real clock", async () => {
    const requested = stubGithubKeys();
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

  it("refuses a token that is already expired by the real clock", async () => {
    stubGithubKeys();
    const token = await new SignJWT({ ...VALID_CLAIMS })
      .setProtectedHeader({ alg: "RS256", kid: "test-key" })
      .setExpirationTime(new Date(Date.now() - 60_000))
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

    const response = await entry.fetch(
      new Request("https://example.com/api/internal/analysis-config"),
      { DB: api.db },
    );

    expect(response.status).toBe(401);
    expect(requested).toEqual([]);
  });
});
