import { jwtVerify } from "jose";
import type { JWTVerifyGetKey } from "jose";
import type { MiddlewareHandler } from "hono";
import { ApiError } from "./errors";
import type { AppEnv } from "./types";

/** docs/design.md 6: the only workflow that may call the internal API. */
const EXPECTED = {
  issuer: "https://token.actions.githubusercontent.com",
  audience: "tech-blog-wordcloud",
  repository: "kishimin/tech-blog-wordcloud",
  workflowRef:
    "kishimin/tech-blog-wordcloud/.github/workflows/analyze.yml@refs/heads/main",
};

const BEARER = /^Bearer (\S+)$/i;

const unauthorized = (): ApiError =>
  new ApiError(401, "unauthorized", "invalid or missing token");

async function verified(
  token: string,
  jwks: JWTVerifyGetKey,
  now: Date,
): Promise<boolean> {
  try {
    const { payload } = await jwtVerify(token, jwks, {
      algorithms: ["RS256"],
      issuer: EXPECTED.issuer,
      audience: EXPECTED.audience,
      requiredClaims: ["exp"],
      currentDate: now,
    });
    return (
      payload.repository === EXPECTED.repository &&
      payload.workflow_ref === EXPECTED.workflowRef
    );
  } catch {
    // Every failure is one answer, so that the response does not tell what to forge next.
    return false;
  }
}

/** Lets a request pass only with a GitHub Actions OIDC token of the expected workflow. */
export function oidcAuth(
  jwks: JWTVerifyGetKey,
  now: () => Date,
): MiddlewareHandler<AppEnv> {
  return async (c, next) => {
    const token = BEARER.exec(c.req.header("Authorization") ?? "")?.[1];
    if (token === undefined || !(await verified(token, jwks, now()))) {
      throw unauthorized();
    }
    await next();
  };
}
