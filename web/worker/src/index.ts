import { createRemoteJWKSet } from "jose";
import type { JWTVerifyGetKey } from "jose";
import { createApp } from "./app";
import { startWaitingAnalysis } from "./start-analysis";
import type { AppOptions, Env } from "./types";

/** The keys GitHub signs the OIDC tokens of Actions with (docs/design.md 6). */
const GITHUB_JWKS_URL = new URL(
  "https://token.actions.githubusercontent.com/.well-known/jwks",
);

const accessKeys = new Map<string, JWTVerifyGetKey>();

/** The keys of an Access team. They are kept, so that not every request fetches them. */
function accessJwks(teamDomain: string): JWTVerifyGetKey {
  const known = accessKeys.get(teamDomain);
  if (known !== undefined) {
    return known;
  }
  const keys = createRemoteJWKSet(new URL("/cdn-cgi/access/certs", teamDomain));
  accessKeys.set(teamDomain, keys);
  return keys;
}

/** The real clock, GitHub's keys and the network, and nothing settable. */
const options: AppOptions = {
  now: () => new Date(),
  jwks: createRemoteJWKSet(GITHUB_JWKS_URL),
  accessJwks,
  send: (request) => fetch(request),
};
const app = createApp(options);

/** The entry of the deployed Worker. */
export default {
  fetch: app.fetch,
  /** Cloudflare calls it by the `crons` of wrangler.jsonc. */
  scheduled: (_controller: unknown, env: Env): Promise<void> =>
    startWaitingAnalysis(env, options),
};
