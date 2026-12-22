import { Hono } from "hono";
import { accessAuth } from "./access";
import { notFound } from "./errors";
import type { AppEnv, AppOptions } from "./types";

/** `/admin`: the page itself, behind the same check as its API (docs/design.md 6). */
export function adminSite(options: AppOptions): Hono<AppEnv> {
  const site = new Hono<AppEnv>();
  site.use("*", accessAuth(options));
  site.get("*", (c) => {
    if (c.env.ASSETS === undefined) {
      throw notFound();
    }
    return c.env.ASSETS.fetch(c.req.raw);
  });
  return site;
}
