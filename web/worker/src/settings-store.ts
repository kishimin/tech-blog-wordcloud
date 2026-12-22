import { z } from "zod";
import { PARTS_OF_SPEECH } from "./setting-rules";
import type { D1Database, D1PreparedStatement } from "./types";

export interface Settings {
  qiitaUserId: string;
  zennUsername: string;
  includedPos: string[];
}

export interface DictionaryEntry {
  surface: string;
  reading: string;
  normalizedForm: string;
  pos: "proper" | "common";
}

/** The two lists whose items are added and removed one by one. */
const LISTS = {
  excluded_words: "word",
  user_dictionary: "surface",
} as const;

type List = keyof typeof LISTS;

const wordRows = z.array(
  z.object({ word: z.string(), created_at: z.string() }),
);
const runRows = z.array(
  z.object({
    reason: z.string(),
    requested_at: z.string(),
    status: z.string(),
    github_run_url: z.string().nullable(),
  }),
);

/**
 * Asks for an analysis if `condition` holds. It goes into the batch of the change itself, so
 * that both take effect or neither does.
 */
function askForAnalysis(
  db: D1Database,
  reason: "manual" | "settings",
  now: Date,
  condition = "1",
  ...values: unknown[]
): D1PreparedStatement {
  return db
    .prepare(
      `INSERT INTO analysis_runs (reason, status, requested_at) SELECT ?, 'queued', ? WHERE ${condition}`,
    )
    .bind(reason, now.toISOString(), ...values);
}

const isListed = (list: List): string =>
  `EXISTS (SELECT 1 FROM ${list} WHERE ${LISTS[list]} = ?)`;

export async function saveSettings(
  db: D1Database,
  settings: Settings,
  now: Date,
): Promise<void> {
  const pos = PARTS_OF_SPEECH.filter((each) =>
    settings.includedPos.includes(each),
  );
  await db.batch([
    db
      .prepare(
        "UPDATE settings SET qiita_user_id = ?, zenn_username = ?, updated_at = ? WHERE id = 1",
      )
      .bind(settings.qiitaUserId, settings.zennUsername, now.toISOString()),
    db.prepare("DELETE FROM included_pos"),
    db
      .prepare(
        "INSERT INTO included_pos (pos) SELECT value FROM json_each(?) ORDER BY key",
      )
      .bind(JSON.stringify(pos)),
    askForAnalysis(db, "settings", now),
  ]);
}

/** False when the item is already listed, and then nothing changes. */
async function addTo(
  db: D1Database,
  list: List,
  key: string,
  insert: D1PreparedStatement,
  now: Date,
): Promise<boolean> {
  // The request comes first: once the item is in, whether it was new can no longer be told.
  const [asked] = await db.batch([
    askForAnalysis(db, "settings", now, `NOT ${isListed(list)}`, key),
    insert,
  ]);
  return asked?.meta.changes === 1;
}

export async function addExcludedWord(
  db: D1Database,
  word: string,
  now: Date,
): Promise<boolean> {
  const insert = db
    .prepare(
      "INSERT INTO excluded_words (word, created_at) VALUES (?, ?) ON CONFLICT DO NOTHING",
    )
    .bind(word, now.toISOString());
  return addTo(db, "excluded_words", word, insert, now);
}

export async function addDictionaryEntry(
  db: D1Database,
  entry: DictionaryEntry,
  now: Date,
): Promise<boolean> {
  const insert = db
    .prepare(
      `INSERT INTO user_dictionary (surface, reading, normalized_form, pos, created_at)
       VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING`,
    )
    .bind(
      entry.surface,
      entry.reading,
      entry.normalizedForm,
      entry.pos,
      now.toISOString(),
    );
  return addTo(db, "user_dictionary", entry.surface, insert, now);
}

/** False when the item is not listed, and then nothing changes. */
export async function removeFrom(
  db: D1Database,
  list: List,
  key: string,
  now: Date,
): Promise<boolean> {
  const [asked] = await db.batch([
    askForAnalysis(db, "settings", now, isListed(list), key),
    db.prepare(`DELETE FROM ${list} WHERE ${LISTS[list]} = ?`).bind(key),
  ]);
  return asked?.meta.changes === 1;
}

export async function listExcludedWords(
  db: D1Database,
): Promise<{ word: string; createdAt: string }[]> {
  const [rows] = await db.batch([
    db.prepare("SELECT word, created_at FROM excluded_words ORDER BY word"),
  ]);
  return wordRows
    .parse(rows?.results)
    .map((row) => ({ word: row.word, createdAt: row.created_at }));
}

export async function requestAnalysis(
  db: D1Database,
  now: Date,
): Promise<void> {
  await db.batch([askForAnalysis(db, "manual", now)]);
}

/** The latest requests, the newest first. */
export async function listRuns(db: D1Database): Promise<
  {
    reason: string;
    requestedAt: string;
    status: string;
    url: string | null;
  }[]
> {
  const [rows] = await db.batch([
    db.prepare(
      `SELECT reason, requested_at, status, github_run_url FROM analysis_runs
       ORDER BY requested_at DESC, id DESC LIMIT 10`,
    ),
  ]);
  return runRows.parse(rows?.results).map((row) => ({
    reason: row.reason,
    requestedAt: row.requested_at,
    status: row.status,
    url: row.github_run_url,
  }));
}
