import { Hono } from "hono";
import { adminRoutes } from "./admin-routes";
import { adminSite } from "./admin-site";
import { ApiError, errorResponse, notFound } from "./errors";
import { internalRoutes } from "./internal-routes";
import { publicRoutes } from "./public-routes";
import type { AppEnv, AppOptions } from "./types";

export type { AppOptions, Env } from "./types";

/** The Worker's whole API, with the clock and the public keys given by the caller. */
export function createApp(options: AppOptions): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  app.route("/api/internal", internalRoutes(options));
  app.route("/api/admin", adminRoutes(options));
  app.route("/admin", adminSite(options));
  app.route("/api/public", publicRoutes());
  app.notFound(() => errorResponse(notFound()));
  app.onError((error) => {
    if (error instanceof ApiError) {
      return errorResponse(error);
    }
    // The cause stays out of the answer and the log: it may hold what the caller sent.
    console.error("internal_error", error.name);
    return errorResponse(new ApiError(500, "internal_error", "internal error"));
  });
  return app;
}
