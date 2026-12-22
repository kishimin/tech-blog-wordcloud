import { Hono } from "hono";
import { accessAuth } from "./access";
import { notFound } from "./errors";
import type { AppEnv, AppOptions } from "./types";

/** `/admin`: the page itself, behind the same check as its API (docs/design.md 6). */
export function adminSite(options: AppOptions): Hono<AppEnv> {
  const site = new Hono<AppEnv>();
  site.use("*", accessAuth(options));
  site.get("*", async (c) => {
    if (c.env.ASSETS === undefined) {
      throw notFound();
    }
    // Copied, because the headers of a fetched response cannot be changed.
    const page = await c.env.ASSETS.fetch(c.req.raw);
    const response = new Response(page.body, page);
    // Another site could lay the page under its own and lead the owner's clicks to it.
    response.headers.set("Content-Security-Policy", "frame-ancestors 'none'");
    return response;
  });
  return site;
}
