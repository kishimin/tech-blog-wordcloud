import {
  createLocalJWKSet,
  exportJWK,
  generateKeyPair,
  importJWK,
  SignJWT,
} from "jose";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { createApp } from "../src/app";
import { ACCESS_SETTINGS, HarnessPool, TEAM_DOMAIN } from "./support/harness";
import type { Harness, Reply } from "./support/harness";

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

const PAGE = "<title>the admin site</title>";

function withAssets(): { env: object; served: string[] } {
  const served: string[] = [];
  const fetch = (request: Request): Promise<Response> => {
    served.push(request.url);
    return Promise.resolve(new Response(PAGE));
  };
  return { env: { DB: api.db, ...ACCESS_SETTINGS, ASSETS: { fetch } }, served };
}

/** Asks for the page, whose answer depends on nothing but the token. */
async function pageWith(
  token: string | undefined,
  settings: object = {},
): Promise<Reply> {
  const { env } = withAssets();
  return api.send(
    "GET",
    "/admin/",
    token === undefined
      ? {}
      : { headers: { "Cf-Access-Jwt-Assertion": token } },
    { ...env, ...settings },
  );
}

describe("the Access check of the admin site", () => {
  it("lets a token of the team and the application pass", async () => {
    const reply = await pageWith(await api.accessToken());

    expect(reply).toMatchObject({ status: 200, body: PAGE });
    expect(api.askedTeams).toEqual([TEAM_DOMAIN]);
  });

  it("answers a forbidden error in the common shape, and tells nothing of the reason", async () => {
    const token = await api.accessToken({ claims: { aud: "other" } });

    const reply = await pageWith(token);

    expect(reply.status).toBe(403);
    expect(reply.body).toEqual({
      error: {
        code: "forbidden",
        message: "Cloudflare Access did not let this request pass",
      },
    });
  });

  it("asks for no key when there is no token", async () => {
    expect((await pageWith(undefined)).status).toBe(403);
    expect((await pageWith("")).status).toBe(403);
    expect(api.askedTeams).toEqual([]);
  });

  it.each([{ claim: "iss" }, { claim: "aud" }])(
    "refuses a token without $claim",
    async ({ claim }) => {
      expect(
        (await pageWith(await api.accessToken({ omit: [claim] }))).status,
      ).toBe(403);
    },
  );

  it("refuses a token of another team", async () => {
    const token = await api.accessToken({
      claims: { iss: `${TEAM_DOMAIN}.example.com` },
    });

    expect((await pageWith(token)).status).toBe(403);
  });

  it("refuses the token of the analysis workflow", async () => {
    expect((await pageWith(await api.token())).status).toBe(403);
  });

  it("judges the expiry by the injected clock, and needs one", async () => {
    const token = await api.accessToken({
      expiresAt: new Date("2026-03-10T18:30:00Z"),
    });

    api.setTime("2026-03-10T18:29:00Z");
    expect((await pageWith(token)).status).toBe(200);
    api.setTime("2026-03-10T18:31:00Z");
    expect((await pageWith(token)).status).toBe(403);
    const endless = await api.accessToken({ expiresAt: null });
    expect((await pageWith(endless)).status).toBe(403);
  });

  it("refuses a signature of another key, and an algorithm other than RS256", async () => {
    const claims = { iss: TEAM_DOMAIN, aud: ACCESS_SETTINGS.ACCESS_AUD };
    for (const token of [
      await api.tokenOfAnotherKey(claims),
      await api.tokenOfAnotherAlgorithm("hs256", claims),
      await api.tokenOfAnotherAlgorithm("none", claims),
    ]) {
      expect((await pageWith(token)).status).toBe(403);
    }
  });

  it.each([
    { ACCESS_TEAM_DOMAIN: undefined },
    { ACCESS_TEAM_DOMAIN: "" },
    { ACCESS_AUD: undefined },
    { ACCESS_AUD: "" },
  ])("closes the site while a setting is missing: %j", async (settings) => {
    const claims = { iss: "", aud: "" };

    expect((await pageWith(await api.accessToken(), settings)).status).toBe(
      403,
    );
    expect(
      (await pageWith(await api.accessToken({ claims }), settings)).status,
    ).toBe(403);
    expect(api.askedTeams).toEqual([]);
  });
});

describe("the algorithm of the token", () => {
  it("is RS256 even when a key of the team would allow another", async () => {
    const { privateKey, publicKey } = await generateKeyPair("PS256", {
      extractable: true,
    });
    // Without `alg`, the key itself does not say what it is for.
    const anyRsa = await exportJWK(publicKey);
    expect(anyRsa).not.toHaveProperty("alg");
    const app = createApp({
      now: () => new Date(NOW),
      jwks: createLocalJWKSet({ keys: [] }),
      accessJwks: () =>
        createLocalJWKSet({ keys: [{ ...anyRsa, kid: "any" }] }),
    });
    const statusWith = async (alg: string): Promise<number> => {
      const key = await importJWK(await exportJWK(privateKey), alg);
      const token = await new SignJWT({
        iss: TEAM_DOMAIN,
        aud: ACCESS_SETTINGS.ACCESS_AUD,
      })
        .setProtectedHeader({ alg, kid: "any" })
        .setExpirationTime(new Date("2026-03-10T19:00:00Z"))
        .sign(key);
      const headers = { "Cf-Access-Jwt-Assertion": token };
      return (await app.request("/admin/", { headers }, withAssets().env))
        .status;
    };

    expect(await statusWith("PS256")).toBe(403);
    expect(await statusWith("RS256")).toBe(200);
  });
});

describe("the page of the admin site", () => {
  it("cannot be shown inside a page of another site", async () => {
    const { headers } = await pageWith(await api.accessToken());

    expect(headers.get("Content-Security-Policy")).toBe(
      "frame-ancestors 'none'",
    );
  });

  it("is what Static Assets has for the requested path", async () => {
    const { env, served } = withAssets();
    const headers = { "Cf-Access-Jwt-Assertion": await api.accessToken() };

    for (const path of ["/admin", "/admin/", "/admin/index.html"]) {
      expect((await api.send("GET", path, { headers }, env)).status).toBe(200);
    }

    expect(served.map((url) => new URL(url).pathname)).toEqual([
      "/admin",
      "/admin/",
      "/admin/index.html",
    ]);
  });

  it("is never asked of Static Assets for a refused request", async () => {
    const { env, served } = withAssets();

    for (const path of ["/admin", "/admin/", "/admin/index.html"]) {
      expect((await api.send("GET", path, {}, env)).status).toBe(403);
    }

    expect(served).toEqual([]);
  });

  it("is not found while the Worker has no Static Assets", async () => {
    const reply = await pageWith(await api.accessToken(), {
      ASSETS: undefined,
    });

    expect(reply).toMatchObject({
      status: 404,
      body: { error: { code: "not_found" } },
    });
  });
});
