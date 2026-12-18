/**
 * Runs the Worker's app in-process against a throwaway D1 database, with a controlled clock
 * and signing keys made on the spot. Nothing here connects to an external service.
 */
import { readdir, readFile } from "node:fs/promises";
import { createLocalJWKSet, exportJWK, generateKeyPair, SignJWT } from "jose";
import type { CryptoKey, JWTVerifyGetKey } from "jose";
import { Miniflare } from "miniflare";

type Database = Awaited<ReturnType<Miniflare["getD1Database"]>>;

interface WorkerApp {
  request(
    path: string,
    init: RequestInit,
    env: { DB: Database },
  ): Response | Promise<Response>;
}

interface WorkerModule {
  createApp(options: { now: () => Date; jwks: JWTVerifyGetKey }): WorkerApp;
}

export type Reason = "schedule" | "manual" | "settings";

export interface Run {
  id: number;
  reason: string;
  status: string;
}

export type JsonObject = Record<string, unknown>;

export interface Reply {
  status: number;
  /** The parsed JSON, the text when it is not JSON, or undefined when it is empty. */
  body: unknown;
}

const MIGRATIONS = new URL("../web/migrations/", import.meta.url);
const KEY_ID = "test-key";
const RUN_URL =
  "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/123";

/** The claims docs/design.md 6 requires, as GitHub Actions issues them. */
export const VALID_CLAIMS = {
  iss: "https://token.actions.githubusercontent.com",
  aud: "tech-blog-wordcloud",
  repository: "kishimin/tech-blog-wordcloud",
  workflow_ref:
    "kishimin/tech-blog-wordcloud/.github/workflows/analyze.yml@refs/heads/main",
};

export function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The instant of an ISO 8601 text, so that `Z` and `.000Z` compare as equal. */
export function instant(value: unknown): number {
  return typeof value === "string" ? Date.parse(value) : Number.NaN;
}

function isWorkerModule(value: unknown): value is WorkerModule {
  return (
    typeof value === "object" &&
    value !== null &&
    "createApp" in value &&
    typeof value.createApp === "function"
  );
}

async function loadWorker(): Promise<WorkerModule> {
  const loaded: unknown = await import("../web/worker/src/app");
  if (!isWorkerModule(loaded)) {
    throw new Error("web/worker/src/app.ts does not export createApp");
  }
  return loaded;
}

/** Splits a migration into statements: D1 prepares one statement at a time. */
function splitStatements(sql: string): string[] {
  const tokens =
    sql.match(
      /'(?:[^']|'')*'|"(?:[^"]|"")*"|--[^\n]*|\/\*[\s\S]*?\*\/|;|[^'"\-/;]+|[-/]/g,
    ) ?? [];
  const statements: string[] = [];
  let current = "";
  for (const token of tokens) {
    if (token.startsWith("--") || token.startsWith("/*")) {
      current += " ";
      continue;
    }
    // The semicolons inside a trigger's body do not end the statement.
    const insideTrigger =
      /^\s*CREATE\s+(?:TEMP\w*\s+)?TRIGGER\b/i.test(current) &&
      !/\bEND\s*$/i.test(current);
    if (token !== ";" || insideTrigger) {
      current += token;
      continue;
    }
    statements.push(current.trim());
    current = "";
  }
  return [...statements, current.trim()].filter((text) => text !== "");
}

async function applyMigrations(db: Database): Promise<void> {
  const names = (await readdir(MIGRATIONS)).filter((name) =>
    name.endsWith(".sql"),
  );
  for (const name of names.toSorted()) {
    const sql = await readFile(new URL(name, MIGRATIONS), "utf8");
    await db.batch(splitStatements(sql).map((text) => db.prepare(text)));
  }
}

interface SigningKeys {
  trusted: CryptoKey;
  untrusted: CryptoKey;
  jwks: JWTVerifyGetKey;
}

async function makeSigningKeys(): Promise<SigningKeys> {
  const trusted = await generateKeyPair("RS256");
  const untrusted = await generateKeyPair("RS256");
  const publicJwk = await exportJWK(trusted.publicKey);
  return {
    trusted: trusted.privateKey,
    untrusted: untrusted.privateKey,
    jwks: createLocalJWKSet({
      keys: [{ ...publicJwk, kid: KEY_ID, alg: "RS256", use: "sig" }],
    }),
  };
}

const DATABASES_PER_SERVER = 100;

function startServer(): Miniflare {
  const names = Array.from(
    { length: DATABASES_PER_SERVER },
    (_, index) => `DB${String(index)}`,
  );
  return new Miniflare({
    workers: [
      {
        config: {
          name: "acceptance",
          compatibilityDate: "2026-12-01",
          manifest: {
            mainModule: "index.js",
            modules: {
              "index.js": { type: "esm", contents: "export default {}" },
            },
          },
          env: Object.fromEntries(
            names.map((id): [string, { type: "d1"; id: string }] => [
              id,
              { type: "d1", id },
            ]),
          ),
        },
      },
    ],
  });
}

/**
 * What the tests of a file share because it is slow to make: the signing keys, which never
 * change, and the local D1 server. Each test gets a database of its own that no other test
 * has touched.
 */
export class TestBed {
  #keys: Promise<SigningKeys> | undefined;
  #server: Miniflare | undefined;
  #used = 0;

  /** A Worker whose database has just been migrated and holds nothing else. */
  async start(now: string): Promise<Harness> {
    const worker = await loadWorker();
    this.#keys ??= makeSigningKeys();
    const keys = await this.#keys;
    const db = await this.#emptyDatabase();
    await applyMigrations(db);
    return new Harness({ db, worker, keys, now });
  }

  async stop(): Promise<void> {
    await this.#server?.dispose();
    this.#server = undefined;
    this.#used = 0;
  }

  async #emptyDatabase(): Promise<Database> {
    if (this.#used === DATABASES_PER_SERVER) {
      await this.stop();
    }
    this.#server ??= startServer();
    const name = `DB${String(this.#used)}`;
    this.#used += 1;
    return this.#server.getD1Database(name);
  }
}

export class Harness {
  readonly #db: Database;
  readonly #app: WorkerApp;
  readonly #keys: SigningKeys;
  #now: Date;

  constructor(parts: {
    db: Database;
    worker: WorkerModule;
    keys: SigningKeys;
    now: string;
  }) {
    this.#db = parts.db;
    this.#keys = parts.keys;
    this.#now = new Date(parts.now);
    this.#app = parts.worker.createApp({
      now: () => new Date(this.#now),
      jwks: parts.keys.jwks,
    });
  }

  setTime(now: string): void {
    this.#now = new Date(now);
  }

  advanceMinutes(minutes: number): void {
    this.#now = new Date(this.#now.getTime() + minutes * 60_000);
  }

  /**
   * A signed OIDC token. Every test clock is in the past, so a token is expired, or not yet
   * expired, by both the injected clock and the real one.
   */
  async token(
    options: {
      claims?: Partial<typeof VALID_CLAIMS>;
      expired?: boolean;
      untrustedKey?: boolean;
    } = {},
  ): Promise<string> {
    const issuedAt = new Date(this.#now.getTime() - 60 * 60_000);
    const expiresAt =
      options.expired === true
        ? new Date(this.#now.getTime() - 30 * 60_000)
        : new Date("2100-01-01T00:00:00Z");
    return new SignJWT({ ...VALID_CLAIMS, ...options.claims })
      .setProtectedHeader({ alg: "RS256", kid: KEY_ID, typ: "JWT" })
      .setIssuedAt(issuedAt)
      .setNotBefore(issuedAt)
      .setExpirationTime(expiresAt)
      .sign(
        options.untrustedKey === true
          ? this.#keys.untrusted
          : this.#keys.trusted,
      );
  }

  /** Sends a request as it is; the Authorization header is left out when undefined. */
  async send(
    method: string,
    path: string,
    options: { authorization?: string | undefined; body?: string } = {},
  ): Promise<Reply> {
    const headers = new Headers();
    if (options.authorization !== undefined) {
      headers.set("Authorization", options.authorization);
    }
    const init: RequestInit = { method, headers };
    if (options.body !== undefined) {
      headers.set("Content-Type", "application/json");
      init.body = options.body;
    }
    const response = await this.#app.request(path, init, { DB: this.#db });
    const text = await response.text();
    let body: unknown;
    try {
      body = text === "" ? undefined : JSON.parse(text);
    } catch {
      body = text;
    }
    return { status: response.status, body };
  }

  /** Calls the internal API as the analysis workflow does, with a valid token. */
  async internal(
    method: string,
    path: string,
    body?: JsonObject,
  ): Promise<Reply> {
    const authorization = `Bearer ${await this.token()}`;
    return this.send(method, `/api/internal${path}`, {
      authorization,
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
  }

  async claim(): Promise<Reply> {
    return this.internal("POST", "/analysis-runs/claim", {
      githubRunUrl: RUN_URL,
    });
  }

  /** Claims and returns what was handed over; throws when nothing was. */
  async claimRun(): Promise<{ runId: number; reasons: Set<unknown> }> {
    const { status, body } = await this.claim();
    if (
      status !== 200 ||
      !isObject(body) ||
      typeof body.runId !== "number" ||
      !Array.isArray(body.reasons)
    ) {
      throw new Error(
        `claim handed over no run: ${String(status)} ${JSON.stringify(body)}`,
      );
    }
    return { runId: body.runId, reasons: new Set(body.reasons) };
  }

  async finish(runId: number, status: "success" | "failure"): Promise<Reply> {
    return this.internal("POST", `/analysis-runs/${String(runId)}/finish`, {
      status,
    });
  }

  /** Adds a request for analysis as the admin API (#8) will, and returns its id. */
  async addRun(
    reason: Reason,
    requestedAt: string = this.#now.toISOString(),
    status: "queued" | "success" = "queued",
  ): Promise<number> {
    const id = Math.max(0, ...(await this.runs()).map((run) => run.id)) + 1;
    const finished = status === "success";
    const finishedAt = finished ? requestedAt : null;
    await this.#db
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
        finishedAt,
        finishedAt,
        finished ? id : null,
      )
      .run();
    return id;
  }

  async runs(): Promise<Run[]> {
    const { results } = await this.#db
      .prepare("SELECT id, reason, status FROM analysis_runs ORDER BY id")
      .all<Run>();
    return results.map(({ id, reason, status }) => ({ id, reason, status }));
  }

  async statusOf(id: number): Promise<string | undefined> {
    return (await this.runs()).find((run) => run.id === id)?.status;
  }

  /** Runs one whole analysis that registers `results`, as the workflow does. */
  async analyze(results: JsonObject): Promise<void> {
    await this.addRun("manual");
    const { runId } = await this.claimRun();
    const registered = await this.internal("PUT", "/results", {
      ...results,
      runId,
    });
    if (registered.status !== 204) {
      throw new Error(
        `the results were not registered: ${JSON.stringify(registered)}`,
      );
    }
    const finished = await this.finish(runId, "success");
    if (finished.status !== 204) {
      throw new Error(`the run did not finish: ${JSON.stringify(finished)}`);
    }
  }

  /** The public list, with its units by `type/key`. */
  async listUnits(): Promise<{
    analyzedAt: unknown;
    units: Map<string, JsonObject>;
  }> {
    const { status, body } = await this.send("GET", "/api/public/units");
    if (status !== 200 || !isObject(body) || !Array.isArray(body.units)) {
      throw new Error(
        `no list of units: ${String(status)} ${JSON.stringify(body)}`,
      );
    }
    const listed: unknown[] = body.units;
    const units = new Map<string, JsonObject>();
    for (const unit of listed) {
      if (!isObject(unit)) {
        throw new Error(`not a unit: ${JSON.stringify(unit)}`);
      }
      units.set(`${String(unit.type)}/${String(unit.key)}`, unit);
    }
    if (units.size !== listed.length) {
      throw new Error("the list repeats a unit");
    }
    return { analyzedAt: body.analyzedAt, units };
  }

  /** One unit, named as `type/key`, from the public API. */
  async getUnit(name: string): Promise<Reply> {
    const [type = "", key = ""] = name.split("/");
    return this.send(
      "GET",
      `/api/public/units/${type}/${encodeURIComponent(key)}`,
    );
  }

  /** Everything a refused request must leave as it was. */
  async snapshot(): Promise<unknown> {
    const { results: runs } = await this.#db
      .prepare("SELECT * FROM analysis_runs ORDER BY id")
      .all();
    const list = await this.listUnits();
    const units: Reply[] = [];
    for (const name of list.units.keys()) {
      units.push(await this.getUnit(name));
    }
    return {
      runs,
      analyzedAt: list.analyzedAt,
      list: [...list.units.values()],
      units,
      config: await this.internal("GET", "/analysis-config"),
    };
  }
}
