import { jwtVerify } from "jose";
import type { MiddlewareHandler } from "hono";
import { forbidden } from "./errors";
import type { AppEnv, AppOptions, Env } from "./types";

type AccessOptions = Pick<AppOptions, "now" | "accessJwks">;

async function verified(
  token: string,
  env: Env,
  { now, accessJwks }: AccessOptions,
): Promise<boolean> {
  const { ACCESS_TEAM_DOMAIN: issuer, ACCESS_AUD: audience } = env;
  // A setting that was forgotten must close the admin site, not leave a check out.
  if (!accessJwks || !issuer || !audience) {
    return false;
  }
  try {
    await jwtVerify(token, accessJwks(issuer), {
      algorithms: ["RS256"],
      issuer,
      audience,
      requiredClaims: ["exp"],
      currentDate: now(),
    });
    return true;
  } catch {
    // Every failure is one answer, so that the response does not tell what to forge next.
    return false;
  }
}

/** Lets a request pass only with a token that Cloudflare Access issued for this application. */
export function accessAuth(options: AccessOptions): MiddlewareHandler<AppEnv> {
  return async (c, next) => {
    const token = c.req.header("Cf-Access-Jwt-Assertion");
    if (!token || !(await verified(token, c.env, options))) {
      throw forbidden();
    }
    await next();
  };
}

/**
 * Refuses a change that a page of another site sends. The browser adds the cookie of Access
 * to it by itself, so its token is valid.
 */
export const sameOriginChanges: MiddlewareHandler<AppEnv> = async (c, next) => {
  const origin = c.req.header("Origin");
  if (
    c.req.method !== "GET" &&
    origin !== undefined &&
    origin !== new URL(c.req.url).origin
  ) {
    throw forbidden();
  }
  await next();
};
