import type { JWTVerifyGetKey } from "jose";

/*
 * The part of D1 that the Worker uses. It is declared here, and not taken from
 * @cloudflare/workers-types, because that package's global declarations do not compile
 * together with this project's `lib` setting.
 */
export interface D1PreparedStatement {
  bind(...values: unknown[]): D1PreparedStatement;
}

export interface D1Result {
  results: unknown[];
  meta: { changes: number };
}

export interface D1Database {
  prepare(query: string): D1PreparedStatement;
  /** The statements run in order as one transaction: all of them take effect, or none. */
  batch(statements: D1PreparedStatement[]): Promise<D1Result[]>;
}

/** The Worker's bindings. */
export interface Env {
  DB: D1Database;
  /** The built pages. They are bound when the Worker is deployed. */
  ASSETS?: { fetch(request: Request): Promise<Response> } | undefined;
  /** The Access team that issues the tokens, as `https://<team>.cloudflareaccess.com`. */
  ACCESS_TEAM_DOMAIN?: string | undefined;
  ACCESS_AUD?: string | undefined;
  /** The one secret: it starts the analysis (docs/design.md 8.2). Without it, nothing does. */
  GITHUB_DISPATCH_TOKEN?: string | undefined;
}

export interface AppEnv {
  Bindings: Env;
}

/**
 * What differs between production and a test. They are arguments, not settings read from the
 * environment, so that no deployed value can loosen the OIDC check (docs/design.md 7.3).
 */
export interface AppOptions {
  now: () => Date;
  jwks: JWTVerifyGetKey;
  /** The keys that an Access team signs with. Without it, the admin site stays closed. */
  accessJwks?: (teamDomain: string) => JWTVerifyGetKey;
  /** Sends a request to GitHub. Without it, the analysis is not started from here. */
  send?: (request: Request) => Promise<Response>;
}
