import { z } from "zod";
import { chunkByBytes } from "./chunks";
import type { Results } from "./results";
import type { D1Database } from "./types";

/**
 * D1 refuses a row or a value over 2 MB, and a statement binds at most 100 values
 * (https://developers.cloudflare.com/d1/platform/limits/). The rows are therefore passed to
 * SQL as JSON texts of about 1 MB each and unpacked there by `json_each`, which takes one
 * bound value however many rows it holds.
 */
const JSON_TEXT_LIMIT_BYTES = 1_000_000;

/** The request still holds a run that is in progress, judged inside the same transaction. */
const RUN_IN_PROGRESS =
  "EXISTS (SELECT 1 FROM analysis_runs WHERE run_id = ? AND status = 'in_progress')";

/** The year of an article is taken in Japan time (docs/design.md 3.2). */
const JAPAN_YEAR = "strftime('%Y', published_at, '+9 hours')";

const verdict = z.array(z.object({ running: z.number() }));

/**
 * Units that a failed source must keep (docs/design.md 3.3): the source's own, those of its
 * articles, and the years whose articles all belong to failed sources.
 */
const KEPT_UNIT = `(
  (unit_type = 'source' AND unit_key IN (SELECT value FROM json_each(?)))
  OR (unit_type = 'article'
      AND substr(unit_key, 1, instr(unit_key, ':') - 1) IN (SELECT value FROM json_each(?)))
  OR (unit_type = 'year'
      AND EXISTS (SELECT 1 FROM articles WHERE ${JAPAN_YEAR} = clouds.unit_key)
      AND NOT EXISTS (SELECT 1 FROM articles
                      WHERE ${JAPAN_YEAR} = clouds.unit_key
                        AND source NOT IN (SELECT value FROM json_each(?))))
)`;

/**
 * Replaces the articles and units with the registered ones, in one batch (one transaction).
 * Every write is guarded by the run still being in progress, so that a run that was given up
 * cannot overwrite what a later run registered. Returns false when it was not in progress,
 * and then nothing has changed.
 */
export async function replaceResults(
  db: D1Database,
  results: Results,
): Promise<boolean> {
  const { runId, analyzedAt } = results;
  const failed = JSON.stringify(results.failedSources);
  const articleInserts = chunkByBytes(
    results.articles,
    JSON_TEXT_LIMIT_BYTES,
  ).map((chunk) =>
    db
      .prepare(
        `INSERT INTO articles (source, source_id, title, url, published_at)
         SELECT json_extract(value, '$.source'), json_extract(value, '$.sourceId'),
                json_extract(value, '$.title'), json_extract(value, '$.url'),
                json_extract(value, '$.publishedAt')
         FROM json_each(?) WHERE ${RUN_IN_PROGRESS}`,
      )
      .bind(JSON.stringify(chunk), runId),
  );
  const unitInserts = chunkByBytes(results.units, JSON_TEXT_LIMIT_BYTES).map(
    (chunk) =>
      db
        .prepare(
          `INSERT OR REPLACE INTO clouds
             (unit_type, unit_key, label, article_count, total_tokens, distinct_tokens, words, analyzed_at)
           SELECT json_extract(value, '$.type'), json_extract(value, '$.key'),
                  json_extract(value, '$.label'), json_extract(value, '$.articleCount'),
                  json_extract(value, '$.totalTokens'), json_extract(value, '$.distinctTokens'),
                  json_extract(value, '$.words'), ?
           FROM json_each(?) WHERE ${RUN_IN_PROGRESS}`,
        )
        .bind(analyzedAt, JSON.stringify(chunk), runId),
  );
  const [checked] = await db.batch([
    db.prepare(`SELECT ${RUN_IN_PROGRESS} AS running`).bind(runId),
    // The clouds go first: which years to keep depends on the articles before they change.
    db
      .prepare(
        `DELETE FROM clouds WHERE ${RUN_IN_PROGRESS} AND NOT ${KEPT_UNIT}`,
      )
      .bind(runId, failed, failed, failed),
    db
      .prepare(
        `DELETE FROM articles WHERE ${RUN_IN_PROGRESS}
           AND source NOT IN (SELECT value FROM json_each(?))`,
      )
      .bind(runId, failed),
    ...articleInserts,
    ...unitInserts,
  ]);
  return verdict.parse(checked?.results)[0]?.running === 1;
}
