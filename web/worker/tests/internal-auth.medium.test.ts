import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { HarnessPool, VALID_CLAIMS } from "./support/harness";
import type { Harness } from "./support/harness";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

const NOW = "2026-03-10T18:00:00Z";
const pool = new HarnessPool();
let api: Harness;

beforeEach(async () => {
  api = await pool.start(NOW);
});

afterAll(async () => {
  await pool.dispose();
});

const PATH = "/api/internal/analysis-config";

async function statusWith(authorization: string | undefined): Promise<number> {
  return (await api.send("GET", PATH, { authorization })).status;
}

describe("the OIDC check of the internal API", () => {
  it("accepts a token that has every required claim", async () => {
    expect(await statusWith(`Bearer ${await api.token()}`)).toBe(200);
  });

  it("answers an unauthorized error in the common shape, and tells nothing of the reason", async () => {
    const reply = await api.send("GET", PATH, {
      authorization: `Bearer ${await api.token({ claims: { aud: "other" } })}`,
    });

    expect(reply.status).toBe(401);
    expect(reply.body).toEqual({
      error: { code: "unauthorized", message: "invalid or missing token" },
    });
    expect(reply.headers.get("Content-Type")).toBe(
      "application/json; charset=utf-8",
    );
  });

  it("does not echo the token", async () => {
    const token = await api.token({ claims: { aud: "other" } });

    const reply = await api.send("GET", PATH, {
      authorization: `Bearer ${token}`,
    });

    expect(JSON.stringify(reply.body)).not.toContain(token);
  });

  it.each([
    { name: "a scheme other than Bearer", header: (t: string) => `Basic ${t}` },
    { name: "no token after Bearer", header: () => "Bearer " },
    { name: "a token that is not a JWT", header: () => "Bearer not-a-jwt" },
    { name: "two tokens", header: (t: string) => `Bearer ${t} ${t}` },
  ])("refuses $name", async ({ header }) => {
    expect(await statusWith(header(await api.token()))).toBe(401);
  });

  it.each([
    { claim: "iss" },
    { claim: "aud" },
    { claim: "repository" },
    { claim: "workflow_ref" },
  ])("refuses a token without $claim", async ({ claim }) => {
    const token = await api.token({ omit: [claim] });

    expect(await statusWith(`Bearer ${token}`)).toBe(401);
  });

  it("refuses a workflow_ref that only starts like the expected one", async () => {
    const token = await api.token({
      claims: { workflow_ref: `${VALID_CLAIMS.workflow_ref}-fork` },
    });

    expect(await statusWith(`Bearer ${token}`)).toBe(401);
  });

  it("refuses a token without an expiry", async () => {
    const token = await api.token({ expiresAt: null });

    expect(await statusWith(`Bearer ${token}`)).toBe(401);
  });

  it("judges the expiry by the injected clock", async () => {
    const token = await api.token({
      expiresAt: new Date("2026-03-10T18:30:00Z"),
    });

    api.setTime("2026-03-10T18:29:00Z");
    expect(await statusWith(`Bearer ${token}`)).toBe(200);
    api.setTime("2026-03-10T18:31:00Z");
    expect(await statusWith(`Bearer ${token}`)).toBe(401);
  });

  it("refuses a token that is not valid yet by the injected clock", async () => {
    const token = await api.token({
      notBefore: new Date("2026-03-10T19:00:00Z"),
    });

    expect(await statusWith(`Bearer ${token}`)).toBe(401);
  });

  it("refuses a signature of another key", async () => {
    const token = await api.tokenOfAnotherKey();

    expect(await statusWith(`Bearer ${token}`)).toBe(401);
  });

  it.each(["hs256", "none"] as const)(
    "refuses an algorithm other than RS256 (%s)",
    async (kind) => {
      const token = await api.tokenOfAnotherAlgorithm(kind);

      expect(await statusWith(`Bearer ${token}`)).toBe(401);
    },
  );

  it("checks the token before it looks for the route", async () => {
    const unknown = "/api/internal/no-such-route";

    expect((await api.send("GET", unknown)).status).toBe(401);
    const reply = await api.send("GET", unknown, {
      authorization: `Bearer ${await api.token()}`,
    });
    expect(reply.status).toBe(404);
    expect(reply.body).toMatchObject({ error: { code: "not_found" } });
  });
});
