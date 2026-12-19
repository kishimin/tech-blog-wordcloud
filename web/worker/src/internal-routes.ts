import { Hono } from "hono";
import { loadAnalysisConfig } from "./analysis-config";
import { jsonResponse } from "./errors";
import { oidcAuth } from "./oidc";
import type { AppEnv, AppOptions } from "./types";

/** `/api/internal`: only the analysis workflow calls it, with its OIDC token. */
export function internalRoutes({ now, jwks }: AppOptions): Hono<AppEnv> {
  const routes = new Hono<AppEnv>();
  routes.use("*", oidcAuth(jwks, now));
  routes.get("/analysis-config", async (c) =>
    jsonResponse(await loadAnalysisConfig(c.env.DB)),
  );
  return routes;
}
