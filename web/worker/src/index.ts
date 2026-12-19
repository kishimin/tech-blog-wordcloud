import { createRemoteJWKSet } from "jose";
import { createApp } from "./app";

/** The keys GitHub signs the OIDC tokens of Actions with (docs/design.md 6). */
const GITHUB_JWKS_URL = new URL(
  "https://token.actions.githubusercontent.com/.well-known/jwks",
);

/** The entry of the deployed Worker: the real clock and GitHub's keys, and nothing settable. */
export default createApp({
  now: () => new Date(),
  jwks: createRemoteJWKSet(GITHUB_JWKS_URL),
});
