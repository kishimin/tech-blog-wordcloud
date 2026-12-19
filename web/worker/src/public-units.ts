import { z } from "zod";
import type { D1Database } from "./types";

const listRows = z.array(
  z.object({
    unit_type: z.string(),
    unit_key: z.string(),
    label: z.string(),
    article_count: z.number(),
    url: z.string().nullable(),
    published_at: z.string().nullable(),
  }),
);
const latestRows = z.array(z.object({ analyzed_at: z.string().nullable() }));
const unitRows = z.array(
  z.object({
    unit_type: z.string(),
    unit_key: z.string(),
    label: z.string(),
    article_count: z.number(),
    total_tokens: z.number(),
    distinct_tokens: z.number(),
    words: z.string(),
    analyzed_at: z.string(),
  }),
);
const words = z.array(z.tuple([z.string(), z.number()]));

export interface UnitListing {
  analyzedAt: string | null;
  units: {
    type: string;
    key: string;
    label: string;
    articleCount: number;
    url?: string;
    publishedAt?: string;
  }[];
}

/**
 * The key of an article unit is `<source>:<sourceId>`. It is split here, and not joined as one
 * concatenated expression, because only the two columns can use the index of
 * UNIQUE (source, source_id): the expression made D1 read every article for every unit.
 *
 * The all unit, the sources, the years (newest first), then the articles (newest first).
 * Ties fall back to the key, so that the order never depends on how D1 happens to scan.
 */
export async function listUnits(db: D1Database): Promise<UnitListing> {
  const [listed, latest] = await db.batch([
    db.prepare(
      `SELECT c.unit_type, c.unit_key, c.label, c.article_count, a.url, a.published_at
       FROM clouds c
       LEFT JOIN articles a
         ON c.unit_type = 'article'
        AND a.source = substr(c.unit_key, 1, instr(c.unit_key, ':') - 1)
        AND a.source_id = substr(c.unit_key, instr(c.unit_key, ':') + 1)
       ORDER BY CASE c.unit_type WHEN 'all' THEN 0 WHEN 'source' THEN 1 WHEN 'year' THEN 2 ELSE 3 END,
                CASE WHEN c.unit_type = 'article' THEN a.published_at END DESC,
                CASE WHEN c.unit_type = 'year' THEN c.unit_key END DESC,
                c.unit_key`,
    ),
    db.prepare("SELECT MAX(analyzed_at) AS analyzed_at FROM clouds"),
  ]);
  return {
    analyzedAt: latestRows.parse(latest?.results)[0]?.analyzed_at ?? null,
    units: listRows.parse(listed?.results).map((row) => ({
      type: row.unit_type,
      key: row.unit_key,
      label: row.label,
      articleCount: row.article_count,
      ...(row.url === null ? {} : { url: row.url }),
      ...(row.published_at === null ? {} : { publishedAt: row.published_at }),
    })),
  };
}

export interface UnitDetail {
  type: string;
  key: string;
  label: string;
  stats: { articleCount: number; totalTokens: number; distinctTokens: number };
  analyzedAt: string;
  words: [string, number][];
}

/** One unit with its words, or undefined when there is no such unit. */
export async function findUnit(
  db: D1Database,
  type: string,
  key: string,
): Promise<UnitDetail | undefined> {
  const [found] = await db.batch([
    db
      .prepare(
        `SELECT unit_type, unit_key, label, article_count, total_tokens, distinct_tokens, words, analyzed_at
         FROM clouds WHERE unit_type = ? AND unit_key = ?`,
      )
      .bind(type, key),
  ]);
  const [row] = unitRows.parse(found?.results);
  if (row === undefined) {
    return undefined;
  }
  return {
    type: row.unit_type,
    key: row.unit_key,
    label: row.label,
    stats: {
      articleCount: row.article_count,
      totalTokens: row.total_tokens,
      distinctTokens: row.distinct_tokens,
    },
    analyzedAt: row.analyzed_at,
    words: words.parse(JSON.parse(row.words)),
  };
}
