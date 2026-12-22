/**
 * Runs the Worker's app in-process as Cloudflare does behind Access: with the settings of
 * docs/design.md 8, a throwaway D1 database, and an Access team whose keys are made on the
 * spot. Nothing here connects to an external service.
 */
import { readdir, readFile } from "node:fs/promises";
import { createLocalJWKSet, exportJWK, generateKeyPair, SignJWT } from "jose";
import type { CryptoKey, JWTVerifyGetKey } from "jose";
import { Miniflare } from "miniflare";
import { isObject, VALID_CLAIMS } from "./worker_api_support";
import type { JsonObject, Reply } from "./worker_api_support";

type Database = Awaited<ReturnType<Miniflare["getD1Database"]>>;

interface Assets {
  fetch(request: Request): Promise<Response>;
}

interface AdminEnv {
  DB: Database;
  ASSETS: Assets;
  ACCESS_TEAM_DOMAIN?: string | undefined;
  ACCESS_AUD?: string | undefined;
}

interface WorkerApp {
  request(
    path: string,
    init: RequestInit,
    env: AdminEnv,
  ): Response | Promise<Response>;
}

interface AppOptions {
  now: () => Date;
  jwks: JWTVerifyGetKey;
  accessJwks?: (teamDomain: string) => JWTVerifyGetKey;
}

interface WorkerModule {
  createApp(options: AppOptions): WorkerApp;
}

export interface Run {
  reason: string;
  requestedAt: string;
  status: string;
  url: string | null;
}

const MIGRATIONS = new URL("../web/migrations/", import.meta.url);
const KEY_ID = "test-key";
export const TEAM_DOMAIN = "https://made-up-team.cloudflareaccess.com";
export const AUDIENCE = "made-up-audience";
/** What `app.request` takes a path to be on. */
export const OWN_ORIGIN = "http://localhost";
export const ADMIN_PAGE = "<title>the admin site</title>";

const TABLES = [
  "settings",
  "included_pos",
  "excluded_words",
  "user_dictionary",
  "analysis_runs",
];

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
          name: "acceptance-admin",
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

/** What the tests of a file share because it is slow to make. */
export class AdminTestBed {
  #keys: Promise<{ access: SigningKeys; github: SigningKeys }> | undefined;
  #server: Miniflare | undefined;
  #used = 0;

  /** A Worker whose database has just been migrated and holds nothing else. */
  async start(now: string): Promise<AdminHarness> {
    const worker = await loadWorker();
    this.#keys ??= Promise.all([makeSigningKeys(), makeSigningKeys()]).then(
      ([access, github]) => ({ access, github }),
    );
    const keys = await this.#keys;
    const db = await this.#emptyDatabase();
    await applyMigrations(db);
    return new AdminHarness({ db, worker, ...keys, now });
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

export interface TokenOptions {
  issuer?: string;
  audience?: string | string[];
  expired?: boolean;
  withoutExpiry?: boolean;
  untrustedKey?: boolean;
}

export interface SendOptions {
  /** The Access token; left out when undefined. */
  token?: string | undefined;
  origin?: string;
  body?: unknown;
}

export class AdminHarness {
  /** The paths that were asked of Static Assets. */
  readonly servedAssets: string[] = [];
  readonly #db: Database;
  readonly #worker: WorkerModule;
  readonly #access: SigningKeys;
  readonly #github: SigningKeys;
  readonly #env: AdminEnv;
  #app: WorkerApp;
  #now: Date;

  constructor(parts: {
    db: Database;
    worker: WorkerModule;
    access: SigningKeys;
    github: SigningKeys;
    now: string;
  }) {
    this.#db = parts.db;
    this.#worker = parts.worker;
    this.#access = parts.access;
    this.#github = parts.github;
    this.#now = new Date(parts.now);
    this.#env = {
      DB: parts.db,
      ASSETS: {
        fetch: (request) => {
          this.servedAssets.push(new URL(request.url).pathname);
          return Promise.resolve(
            new Response(ADMIN_PAGE, {
              headers: { "Content-Type": "text/html" },
            }),
          );
        },
      },
      ACCESS_TEAM_DOMAIN: TEAM_DOMAIN,
      ACCESS_AUD: AUDIENCE,
    };
    this.#app = this.#createApp(true);
  }

  #createApp(withAccessKeys: boolean): WorkerApp {
    return this.#worker.createApp({
      now: () => new Date(this.#now),
      jwks: this.#github.jwks,
      ...(withAccessKeys
        ? {
            accessJwks: (teamDomain: string) => {
              if (teamDomain !== TEAM_DOMAIN) {
                throw new Error("the keys of another team were asked for");
              }
              return this.#access.jwks;
            },
          }
        : {}),
    });
  }

  /** Runs the Worker as when it is given no way to get the keys of the Access team. */
  removeAccessKeys(): void {
    this.#app = this.#createApp(false);
  }

  setAccessSetting(
    name: "ACCESS_TEAM_DOMAIN" | "ACCESS_AUD",
    value: string | undefined,
  ): void {
    this.#env[name] = value;
  }

  setTime(now: string): void {
    this.#now = new Date(now);
  }

  /**
   * A token as Access issues it. Every test clock is in the past, so a token is expired, or
   * not yet expired, by both the injected clock and the real one.
   */
  async token(options: TokenOptions = {}): Promise<string> {
    const issuedAt = new Date(this.#now.getTime() - 60 * 60_000);
    const jwt = new SignJWT({ type: "app" })
      .setProtectedHeader({ alg: "RS256", kid: KEY_ID, typ: "JWT" })
      .setIssuer(options.issuer ?? TEAM_DOMAIN)
      .setAudience(options.audience ?? [AUDIENCE])
      .setSubject("made-up-owner")
      .setIssuedAt(issuedAt);
    if (options.withoutExpiry !== true) {
      jwt.setExpirationTime(
        options.expired === true
          ? new Date(this.#now.getTime() - 30 * 60_000)
          : new Date("2100-01-01T00:00:00Z"),
      );
    }
    return jwt.sign(
      options.untrustedKey === true
        ? this.#access.untrusted
        : this.#access.trusted,
    );
  }

  async #githubToken(): Promise<string> {
    return new SignJWT(VALID_CLAIMS)
      .setProtectedHeader({ alg: "RS256", kid: KEY_ID, typ: "JWT" })
      .setIssuedAt(new Date(this.#now.getTime() - 60_000))
      .setExpirationTime(new Date("2100-01-01T00:00:00Z"))
      .sign(this.#github.trusted);
  }

  async #request(
    method: string,
    path: string,
    headers: Headers,
    body?: unknown,
  ): Promise<Reply & { headers: Headers }> {
    const init: RequestInit = { method, headers };
    if (body !== undefined) {
      headers.set("Content-Type", "application/json");
      init.body = typeof body === "string" ? body : JSON.stringify(body);
    }
    const response = await this.#app.request(path, init, this.#env);
    const text = await response.text();
    let parsed: unknown;
    try {
      parsed = text === "" ? undefined : JSON.parse(text);
    } catch {
      parsed = text;
    }
    return { status: response.status, body: parsed, headers: response.headers };
  }

  async send(
    method: string,
    path: string,
    options: SendOptions = {},
  ): Promise<Reply & { headers: Headers }> {
    const headers = new Headers();
    if (options.token !== undefined) {
      headers.set("Cf-Access-Jwt-Assertion", options.token);
    }
    if (options.origin !== undefined) {
      headers.set("Origin", options.origin);
    }
    return this.#request(method, path, headers, options.body);
  }

  /** Calls the admin API as the owner's browser does behind Access. */
  async admin(method: string, path: string, body?: unknown): Promise<Reply> {
    const { status, body: answer } = await this.send(
      method,
      `/api/admin${path}`,
      {
        token: await this.token(),
        origin: OWN_ORIGIN,
        ...(body === undefined ? {} : { body }),
      },
    );
    return { status, body: answer };
  }

  /** Calls the internal API as the analysis workflow does. */
  async internal(
    method: string,
    path: string,
    body?: JsonObject,
  ): Promise<Reply> {
    const headers = new Headers({
      Authorization: `Bearer ${await this.#githubToken()}`,
    });
    const reply = await this.#request(
      method,
      `/api/internal${path}`,
      headers,
      body,
    );
    return { status: reply.status, body: reply.body };
  }

  async analysisConfig(): Promise<JsonObject> {
    const { status, body } = await this.internal("GET", "/analysis-config");
    if (status !== 200 || !isObject(body)) {
      throw new Error(`no analysis config: ${String(status)}`);
    }
    return body;
  }

  /** The requests for analysis in the order they came, as `reason status`. */
  async requests(): Promise<string[]> {
    const { results } = await this.#db
      .prepare("SELECT reason, status FROM analysis_runs ORDER BY id")
      .all<{ reason: string; status: string }>();
    return results.map(({ reason, status }) => `${reason} ${status}`);
  }

  /** Every row that the admin API may change. */
  async snapshot(): Promise<unknown> {
    const rows: unknown[] = [];
    for (const table of TABLES) {
      const { results } = await this.#db
        .prepare(`SELECT * FROM ${table} ORDER BY rowid`)
        .all();
      rows.push([table, results]);
    }
    return rows;
  }

  /** Makes the database refuse every change of `table` from now on. */
  async breakTable(table: string): Promise<void> {
    await this.#db.batch(
      ["INSERT", "UPDATE", "DELETE"].map((change) =>
        this.#db.prepare(
          `CREATE TRIGGER broken_${change} BEFORE ${change} ON ${table}
           BEGIN SELECT RAISE(ABORT, 'broken for the test'); END`,
        ),
      ),
    );
  }

  async addRun(run: Run): Promise<void> {
    await this.#db
      .prepare(
        "INSERT INTO analysis_runs (reason, requested_at, status, github_run_url) VALUES (?, ?, ?, ?)",
      )
      .bind(run.reason, run.requestedAt, run.status, run.url)
      .run();
  }
}
