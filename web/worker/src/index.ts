import { createRemoteJWKSet } from "jose";
import type { JWTVerifyGetKey } from "jose";
import { createApp } from "./app";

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

/** The entry of the deployed Worker: the real clock and GitHub's keys, and nothing settable. */
export default createApp({
  now: () => new Date(),
  jwks: createRemoteJWKSet(GITHUB_JWKS_URL),
  accessJwks,
});
