import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { DatabasePool } from "./support/database";
import type { Database } from "./support/database";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

const pool = new DatabasePool();
let db: Database;

beforeEach(async () => {
  db = await pool.fresh();
});

afterAll(async () => {
  await pool.dispose();
});

async function rows(sql: string): Promise<Record<string, unknown>[]> {
  const { results } = await db.prepare(sql).all<Record<string, unknown>>();
  return results;
}

async function rejects(sql: string): Promise<void> {
  await expect(db.prepare(sql).run()).rejects.toThrow();
}

describe("the first migration", () => {
  it("creates every table of docs/design.md 3.1", async () => {
    const tables = await rows(
      "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%' ORDER BY name",
    );

    expect(tables.map(({ name }) => name)).toEqual([
      "analysis_runs",
      "articles",
      "clouds",
      "excluded_words",
      "included_pos",
      "settings",
      "user_dictionary",
    ]);
  });

  it("starts with the four parts of speech", async () => {
    const pos = await rows("SELECT pos FROM included_pos ORDER BY rowid");

    expect(pos.map((row) => row.pos)).toEqual([
      "名詞",
      "動詞",
      "形容詞",
      "形状詞",
    ]);
  });

  it("starts with one settings row that has no account", async () => {
    expect(
      await rows("SELECT qiita_user_id, zenn_username FROM settings"),
    ).toEqual([{ qiita_user_id: "", zenn_username: "" }]);
  });

  it("keeps settings to one row", async () => {
    await rejects("INSERT INTO settings (id) VALUES (2)");
  });

  it("refuses a reason or a status that docs/design.md does not name", async () => {
    await rejects(
      "INSERT INTO analysis_runs (reason, requested_at) VALUES ('cron', '2026-03-10T00:00:00.000Z')",
    );
    await rejects(
      "INSERT INTO analysis_runs (reason, status, requested_at) VALUES ('manual', 'done', '2026-03-10T00:00:00.000Z')",
    );
  });

  it("queues a request that names only its reason and time", async () => {
    await db
      .prepare(
        "INSERT INTO analysis_runs (reason, requested_at) VALUES ('manual', '2026-03-10T00:00:00.000Z')",
      )
      .run();

    expect(
      await rows(
        "SELECT status, started_at, finished_at, github_run_url, run_id FROM analysis_runs",
      ),
    ).toEqual([
      {
        status: "queued",
        started_at: null,
        finished_at: null,
        github_run_url: null,
        run_id: null,
      },
    ]);
  });

  it("refuses a source other than qiita and zenn, and the same article twice", async () => {
    const insert = (source: string) =>
      `INSERT INTO articles (source, source_id, title, url, published_at) VALUES ('${source}', 'a', 't', 'https://example.com/a', '2025-01-01T00:00:00.000Z')`;

    await rejects(insert("note"));
    await db.prepare(insert("qiita")).run();
    await rejects(insert("qiita"));
  });

  it("refuses a unit type that docs/design.md 3.2 does not name, and the same unit twice", async () => {
    const insert = (type: string) =>
      `INSERT INTO clouds (unit_type, unit_key, label, article_count, total_tokens, distinct_tokens, words, analyzed_at) VALUES ('${type}', 'all', 'l', 0, 0, 0, '[]', '2026-03-10T00:00:00.000Z')`;

    await rejects(insert("decade"));
    await db.prepare(insert("all")).run();
    await rejects(insert("all"));
  });

  it("refuses a user dictionary part of speech other than proper and common", async () => {
    await rejects(
      "INSERT INTO user_dictionary (surface, reading, normalized_form, pos) VALUES ('s', 'エス', 's', 'verb')",
    );
  });
});
