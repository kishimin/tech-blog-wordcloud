import { Hono } from "hono";
import { z } from "zod";
import { loadAnalysisConfig } from "./analysis-config";
import { claimRun, finishRun } from "./analysis-runs";
import { ApiError, jsonResponse } from "./errors";
import { oidcAuth } from "./oidc";
import { readJson, readText } from "./request-body";
import { parseResults } from "./results";
import { replaceResults } from "./results-store";
import type { AppEnv, AppOptions } from "./types";

/** docs/api-design.md: a results body of more than 10 MB is refused. */
const MAX_RESULTS_BYTES = 10 * 1024 * 1024;

const claimBody = z.object({
  githubRunUrl: z.string().startsWith("https://"),
});
const finishBody = z.object({ status: z.enum(["success", "failure"]) });

/** `/api/internal`: only the analysis workflow calls it, with its OIDC token. */
export function internalRoutes({ now, jwks }: AppOptions): Hono<AppEnv> {
  const routes = new Hono<AppEnv>();
  routes.use("*", oidcAuth(jwks, now));
  routes.get("/analysis-config", async (c) =>
    jsonResponse(await loadAnalysisConfig(c.env.DB)),
  );
  routes.post("/analysis-runs/claim", async (c) => {
    const { githubRunUrl } = await readJson(c.req.raw, claimBody);
    const claimed = await claimRun(c.env.DB, now(), githubRunUrl);
    return claimed === undefined ? c.body(null, 204) : jsonResponse(claimed);
  });
  routes.post("/analysis-runs/:runId/finish", async (c) => {
    const { status } = await readJson(c.req.raw, finishBody);
    const runId = Number(c.req.param("runId"));
    if (!(await finishRun(c.env.DB, runId, status, now()))) {
      throw new ApiError(
        409,
        "conflict",
        "the run does not exist or is not in progress",
      );
    }
    return c.body(null, 204);
  });
  routes.put("/results", async (c) => {
    const parsed = parseResults(await readText(c.req.raw, MAX_RESULTS_BYTES));
    if (!parsed.ok) {
      throw new ApiError(400, "validation_failed", parsed.message);
    }
    if (!(await replaceResults(c.env.DB, parsed.results))) {
      throw new ApiError(
        409,
        "conflict",
        "the run does not exist or is not in progress",
      );
    }
    return c.body(null, 204);
  });
  return routes;
}
