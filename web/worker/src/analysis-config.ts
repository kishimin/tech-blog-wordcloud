import type { D1Database } from "./types";
import { z } from "zod";

const settingsRows = z.array(
  z.object({ qiita_user_id: z.string(), zenn_username: z.string() }),
);
const posRows = z.array(z.object({ pos: z.string() }));
const wordRows = z.array(z.object({ word: z.string() }));
const dictionaryRows = z.array(
  z.object({
    surface: z.string(),
    reading: z.string(),
    normalized_form: z.string(),
    pos: z.string(),
  }),
);

export interface AnalysisConfig {
  qiitaUserId: string;
  zennUsername: string;
  includedPos: string[];
  excludedWords: string[];
  userDictionary: {
    surface: string;
    reading: string;
    normalizedForm: string;
    pos: string;
  }[];
}

/** What the analysis needs to know before it starts. An account that is not set is "". */
export async function loadAnalysisConfig(
  db: D1Database,
): Promise<AnalysisConfig> {
  const [settings, pos, words, dictionary] = await db.batch([
    db.prepare(
      "SELECT qiita_user_id, zenn_username FROM settings WHERE id = 1",
    ),
    db.prepare("SELECT pos FROM included_pos ORDER BY rowid"),
    db.prepare("SELECT word FROM excluded_words ORDER BY word"),
    db.prepare(
      "SELECT surface, reading, normalized_form, pos FROM user_dictionary ORDER BY surface",
    ),
  ]);
  const [account] = settingsRows.parse(settings?.results);
  return {
    qiitaUserId: account?.qiita_user_id ?? "",
    zennUsername: account?.zenn_username ?? "",
    includedPos: posRows.parse(pos?.results).map((row) => row.pos),
    excludedWords: wordRows.parse(words?.results).map((row) => row.word),
    userDictionary: dictionaryRows.parse(dictionary?.results).map((row) => ({
      surface: row.surface,
      reading: row.reading,
      normalizedForm: row.normalized_form,
      pos: row.pos,
    })),
  };
}
