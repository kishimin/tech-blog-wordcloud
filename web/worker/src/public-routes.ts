import { Hono } from "hono";
import { jsonResponse, notFound } from "./errors";
import { findUnit, listUnits } from "./public-units";
import type { AppEnv } from "./types";

/** docs/api-design.md: the public data changes at most once a day, so a cache may keep it. */
const CACHE_CONTROL = "public, max-age=300";

function cacheable(body: unknown): Response {
  const response = jsonResponse(body);
  response.headers.set("Cache-Control", CACHE_CONTROL);
  return response;
}

/** `/api/public`: what the viewing page reads. Anyone may call it. */
export function publicRoutes(): Hono<AppEnv> {
  const routes = new Hono<AppEnv>();
  routes.get("/units", async (c) => cacheable(await listUnits(c.env.DB)));
  routes.get("/units/:type/:key", async (c) => {
    const unit = await findUnit(
      c.env.DB,
      c.req.param("type"),
      c.req.param("key"),
    );
    if (unit === undefined) {
      throw notFound();
    }
    return cacheable(unit);
  });
  return routes;
}
