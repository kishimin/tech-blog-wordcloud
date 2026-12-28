/**
 * Runs the Worker's app in-process against a throwaway D1 database, with a controlled clock
 * and signing keys made on the spot. Nothing here connects to an external service.
 */
import {
  createLocalJWKSet,
  exportJWK,
  generateKeyPair,
  SignJWT,
  UnsecuredJWT,
} from "jose";
import type { CryptoKey, JWTPayload } from "jose";
import { createApp } from "../../src/app";
import { DatabasePool } from "./database";
import type { Database } from "./database";

export const KEY_ID = "test-key";

/** The claims docs/design.md 6 requires, as GitHub Actions issues them. */
export const VALID_CLAIMS = {
  iss: "https://token.actions.githubusercontent.com",
  aud: "tech-blog-wordcloud",
  repository: "kishimin/tech-blog-wordcloud",
  workflow_ref:
    "kishimin/tech-blog-wordcloud/.github/workflows/analyze.yml@refs/heads/main",
};

export const TEAM_DOMAIN = "https://made-up-team.cloudflareaccess.com";
export const AUDIENCE = "made-up-audience";

/** The settings of docs/design.md 8 that the check of Access reads. */
export const ACCESS_SETTINGS = {
  ACCESS_TEAM_DOMAIN: TEAM_DOMAIN,
  ACCESS_AUD: AUDIENCE,
};

export const RUN_URL =
  "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/123";

export interface Keys {
  trusted: CryptoKey;
  jwk: Awaited<ReturnType<typeof exportJWK>>;
}

export async function makeKeys(): Promise<Keys> {
  const { privateKey, publicKey } = await generateKeyPair("RS256");
  return {
    trusted: privateKey,
    jwk: { ...(await exportJWK(publicKey)), kid: KEY_ID, alg: "RS256" },
  };
}

export interface TokenOptions {
  claims?: JWTPayload;
  /** Claims left out of the token. */
  omit?: string[];
  issuedAt?: Date;
  notBefore?: Date;
  expiresAt?: Date | null;
}

export interface Reply {
  status: number;
  headers: Headers;
  /** The parsed JSON, the text when it is not JSON, or undefined when it is empty. */
  body: unknown;
}

export type Row = Record<string, unknown>;

export class Harness {
  readonly db: Database;
  readonly keys: Keys;
  /** The Access teams whose keys were asked for. */
  readonly askedTeams: string[] = [];
  /** What the app sent to GitHub, and how GitHub answers. */
  readonly sent: Request[] = [];
  answerOfGitHub: () => Promise<Response> = () =>
    Promise.resolve(new Response(null, { status: 204 }));
  #now: Date;
  readonly #app: ReturnType<typeof createApp>;

  constructor(db: Database, keys: Keys, now: string) {
    this.db = db;
    this.keys = keys;
    this.#now = new Date(now);
    this.#app = createApp({
      now: () => new Date(this.#now),
      jwks: createLocalJWKSet({ keys: [keys.jwk] }),
      accessJwks: (teamDomain) => {
        this.askedTeams.push(teamDomain);
        return createLocalJWKSet({ keys: [keys.jwk] });
      },
      send: this.sendToGitHub,
    });
  }

  /** Stands in for the network. */
  readonly sendToGitHub = (request: Request): Promise<Response> => {
    this.sent.push(request);
    return this.answerOfGitHub();
  };

  get now(): Date {
    return new Date(this.#now);
  }

  setTime(now: string): void {
    this.#now = new Date(now);
  }

  advanceMinutes(minutes: number): void {
    this.#now = new Date(this.#now.getTime() + minutes * 60_000);
  }

  async token(options: TokenOptions = {}): Promise<string> {
    const claims: Record<string, unknown> = {
      ...VALID_CLAIMS,
      ...options.claims,
    };
    for (const name of options.omit ?? []) {
      Reflect.deleteProperty(claims, name);
    }
    const jwt = new SignJWT(claims)
      .setProtectedHeader({ alg: "RS256", kid: KEY_ID, typ: "JWT" })
      .setIssuedAt(options.issuedAt ?? new Date(this.#now.getTime() - 60_000))
      .setNotBefore(
        options.notBefore ?? new Date(this.#now.getTime() - 60_000),
      );
    if (options.expiresAt !== null) {
      jwt.setExpirationTime(
        options.expiresAt ?? new Date(this.#now.getTime() + 60 * 60_000),
      );
    }
    return jwt.sign(this.keys.trusted);
  }

  /** A token that is signed with the key the app does not trust. */
  async tokenOfAnotherKey(claims: JWTPayload = VALID_CLAIMS): Promise<string> {
    const { privateKey } = await generateKeyPair("RS256");
    return new SignJWT({ ...claims })
      .setProtectedHeader({ alg: "RS256", kid: KEY_ID })
      .setExpirationTime(new Date(this.#now.getTime() + 60_000))
      .sign(privateKey);
  }

  /** A token whose algorithm is not RS256: a shared secret, or none at all. */
  async tokenOfAnotherAlgorithm(
    kind: "hs256" | "none",
    required: JWTPayload = VALID_CLAIMS,
  ): Promise<string> {
    const claims = {
      ...required,
      exp: Math.floor(this.#now.getTime() / 1000) + 3600,
    };
    if (kind === "none") {
      return new UnsecuredJWT(claims).encode();
    }
    return new SignJWT(claims)
      .setProtectedHeader({ alg: "HS256", kid: KEY_ID })
      .sign(new TextEncoder().encode("a-shared-secret-of-sufficient-length!"));
  }

  /** Sends a request as it is; the Authorization header is left out when undefined. */
  async send(
    method: string,
    path: string,
    options: {
      authorization?: string | undefined;
      headers?: Record<string, string>;
      body?: string;
    } = {},
    env: object = { DB: this.db },
  ): Promise<Reply> {
    const headers = new Headers(options.headers);
    if (options.authorization !== undefined) {
      headers.set("Authorization", options.authorization);
    }
    const init: RequestInit = { method, headers };
    if (options.body !== undefined) {
      headers.set("Content-Type", "application/json");
      init.body = options.body;
    }
    const response = await this.#app.request(path, init, env);
    const text = await response.text();
    let body: unknown;
    try {
      body = text === "" ? undefined : JSON.parse(text);
    } catch {
      body = text;
    }
    return { status: response.status, headers: response.headers, body };
  }

  /** A token as Access issues it for the admin site. */
  accessToken(options: TokenOptions = {}): Promise<string> {
    return this.token({
      ...options,
      claims: { iss: TEAM_DOMAIN, aud: [AUDIENCE], ...options.claims },
    });
  }

  /** Calls the admin API as the owner's browser does behind Access. */
  async admin(
    method: string,
    path: string,
    body?: unknown,
    env: object = { DB: this.db, ...ACCESS_SETTINGS },
  ): Promise<Reply> {
    return this.send(
      method,
      `/api/admin${path}`,
      {
        headers: { "Cf-Access-Jwt-Assertion": await this.accessToken() },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      },
      env,
    );
  }

  /** Calls the internal API as the analysis workflow does, with a valid token. */
  async internal(method: string, path: string, body?: unknown): Promise<Reply> {
    return this.send(method, `/api/internal${path}`, {
      authorization: `Bearer ${await this.token()}`,
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
  }

  claim(githubRunUrl: string = RUN_URL): Promise<Reply> {
    return this.internal("POST", "/analysis-runs/claim", { githubRunUrl });
  }

  finish(runId: number, status: "success" | "failure"): Promise<Reply> {
    return this.internal("POST", `/analysis-runs/${String(runId)}/finish`, {
      status,
    });
  }

  /** Claims and returns what was handed over; throws when nothing was. */
  async claimRun(): Promise<{ runId: number; reasons: unknown[] }> {
    const { status, body } = await this.claim();
    if (
      status !== 200 ||
      typeof body !== "object" ||
      body === null ||
      !("runId" in body) ||
      typeof body.runId !== "number" ||
      !("reasons" in body) ||
      !Array.isArray(body.reasons)
    ) {
      throw new Error(
        `claim handed over no run: ${String(status)} ${JSON.stringify(body)}`,
      );
    }
    const reasons: unknown[] = body.reasons;
    return { runId: body.runId, reasons };
  }

  /** Adds a request for analysis as the admin API (#8) will. */
  async addRun(
    reason: "schedule" | "manual" | "settings",
    requestedAt: string = this.#now.toISOString(),
    status: "queued" | "in_progress" | "success" | "failure" = "queued",
    startedAt: string | null = status === "queued" ? null : requestedAt,
  ): Promise<number> {
    const [last] = (await this.rows("SELECT MAX(id) AS id FROM analysis_runs"))
      .map((row) => row.id)
      .filter((id): id is number => typeof id === "number");
    const id = (last ?? 0) + 1;
    const settled = status === "success" || status === "failure";
    await this.db
      .prepare(
        `INSERT INTO analysis_runs
           (id, reason, status, requested_at, started_at, finished_at, run_id)
         VALUES (?, ?, ?, ?, ?, ?, ?)`,
      )
      .bind(
        id,
        reason,
        status,
        requestedAt,
        startedAt,
        settled ? requestedAt : null,
        status === "queued" ? null : id,
      )
      .run();
    return id;
  }

  async rows(sql: string, ...values: unknown[]): Promise<Row[]> {
    const { results } = await this.db
      .prepare(sql)
      .bind(...values)
      .all<Row>();
    return results;
  }

  async statusOf(id: number): Promise<unknown> {
    return (
      await this.rows("SELECT status FROM analysis_runs WHERE id = ?", id)
    )[0]?.status;
  }
}

/** What the tests of a file share because it is slow to make: the signing keys and the D1 server. */
export class HarnessPool {
  readonly #pool = new DatabasePool();
  #keys: Promise<Keys> | undefined;

  async start(now: string): Promise<Harness> {
    this.#keys ??= makeKeys();
    return new Harness(await this.#pool.fresh(), await this.#keys, now);
  }

  dispose(): Promise<void> {
    return this.#pool.dispose();
  }
}
