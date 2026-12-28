import { analysisWaits } from "./analysis-runs";
import type { AppOptions, Env } from "./types";

const DISPATCH_URL =
  "https://api.github.com/repos/kishimin/tech-blog-wordcloud/actions/workflows/analyze.yml/dispatches";
const TIMEOUT_MS = 10_000;

/**
 * Starts the analysis workflow on GitHub (docs/design.md 4.5). It never throws: what was asked
 * for is saved already, and the look every ten minutes starts what could not be started here.
 */
export async function startAnalysis(
  { GITHUB_DISPATCH_TOKEN: token }: Env,
  send: AppOptions["send"],
): Promise<void> {
  if (!token || !send) {
    return;
  }
  try {
    const { ok, status } = await send(
      new Request(DISPATCH_URL, {
        method: "POST",
        headers: {
          Accept: "application/vnd.github+json",
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
          "User-Agent": "tech-blog-wordcloud",
          "X-GitHub-Api-Version": "2026-03-10",
        },
        body: JSON.stringify({ ref: "main" }),
        redirect: "manual",
        signal: AbortSignal.timeout(TIMEOUT_MS),
      }),
    );
    if (!ok) {
      console.error("analysis_start_failed", status);
    }
  } catch (error) {
    // Only the name: a message may quote the request, and the token with it.
    console.error(
      "analysis_start_failed",
      error instanceof Error ? error.name : "unknown",
    );
  }
}

/** Starts the analysis if a request or the daily run waits for it. */
export async function startWaitingAnalysis(
  env: Env,
  { now, send }: Pick<AppOptions, "now" | "send">,
): Promise<void> {
  if (await analysisWaits(env.DB, now())) {
    await startAnalysis(env, send);
  }
}
