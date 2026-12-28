import { z } from "zod";
import { dailyRunWindow } from "./daily-run";
import type { D1Database } from "./types";

/** docs/design.md 4.5: a run that has not finished after this long is given up. */
const LOST_AFTER_MS = 30 * 60_000;

const handedOver = z.array(
  z.object({ run_id: z.number(), reason: z.string() }),
);

/** Before this, a run in progress must have started to count as lost. */
const lostBefore = (now: Date): string =>
  new Date(now.getTime() - LOST_AFTER_MS).toISOString();

export interface ClaimedRun {
  runId: number;
  reasons: string[];
}

/**
 * Hands the queued requests over as one run, if the analysis may start now (docs/design.md 4.5).
 * One batch is one transaction, and a run is handed over only while none is in progress, so
 * claims that arrive together cannot both win.
 */
export async function claimRun(
  db: D1Database,
  now: Date,
  githubRunUrl: string,
): Promise<ClaimedRun | undefined> {
  const at = now.toISOString();
  const daily = dailyRunWindow(now);
  const noneInProgress =
    "NOT EXISTS (SELECT 1 FROM analysis_runs WHERE status = 'in_progress')";
  const [, , taken, handed] = await db.batch([
    db
      .prepare(
        "UPDATE analysis_runs SET status = 'failure', finished_at = ? WHERE status = 'in_progress' AND started_at < ?",
      )
      .bind(at, lostBefore(now)),
    // A daily run that failed still counts, so that it is not retried every 5 minutes.
    db
      .prepare(
        `INSERT INTO analysis_runs (reason, status, requested_at)
         SELECT 'schedule', 'queued', ?
         WHERE ? AND ${noneInProgress}
           AND NOT EXISTS (SELECT 1 FROM analysis_runs WHERE reason = 'schedule' AND requested_at >= ?)`,
      )
      .bind(at, daily.due ? 1 : 0, daily.since),
    db
      .prepare(
        `UPDATE analysis_runs
         SET status = 'in_progress', started_at = ?, github_run_url = ?,
             run_id = (SELECT MIN(id) FROM analysis_runs WHERE status = 'queued')
         WHERE status = 'queued' AND ${noneInProgress}`,
      )
      .bind(at, githubRunUrl),
    db.prepare(
      "SELECT run_id, reason FROM analysis_runs WHERE status = 'in_progress' ORDER BY id",
    ),
  ]);
  const rows = handedOver.parse(handed?.results);
  const [first] = rows;
  if (taken?.meta.changes === 0 || first === undefined) {
    return undefined;
  }
  return {
    runId: first.run_id,
    reasons: [
      ...new Set(handedOver.parse(handed?.results).map((r) => r.reason)),
    ],
  };
}

/** Whether `claimRun` would hand over a run now. Changes nothing. */
export async function analysisWaits(
  db: D1Database,
  now: Date,
): Promise<boolean> {
  const daily = dailyRunWindow(now);
  const [waiting] = await db.batch([
    db
      .prepare(
        `SELECT 1
         WHERE NOT EXISTS (SELECT 1 FROM analysis_runs WHERE status = 'in_progress' AND started_at >= ?)
           AND (EXISTS (SELECT 1 FROM analysis_runs WHERE status = 'queued')
             OR (? AND NOT EXISTS (SELECT 1 FROM analysis_runs WHERE reason = 'schedule' AND requested_at >= ?)))`,
      )
      .bind(lostBefore(now), daily.due ? 1 : 0, daily.since),
  ]);
  return waiting?.results.length === 1;
}

/** Ends the requests of a run that is in progress. False when there is no such run to end. */
export async function finishRun(
  db: D1Database,
  runId: number,
  status: "success" | "failure",
  now: Date,
): Promise<boolean> {
  const [ended] = await db.batch([
    db
      .prepare(
        "UPDATE analysis_runs SET status = ?, finished_at = ? WHERE run_id = ? AND status = 'in_progress'",
      )
      .bind(status, now.toISOString(), runId),
  ]);
  return (ended?.meta.changes ?? 0) > 0;
}
