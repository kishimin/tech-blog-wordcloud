import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { HarnessPool } from "./support/harness";
import type { Harness } from "./support/harness";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

const pool = new HarnessPool();
let api: Harness;

beforeEach(async () => {
  api = await pool.start("2026-03-10T18:00:00Z");
});

afterAll(async () => {
  await pool.dispose();
});

describe("GET /api/internal/analysis-config", () => {
  it("returns the accounts as empty text right after the migration", async () => {
    const { status, body } = await api.internal("GET", "/analysis-config");

    expect(status).toBe(200);
    expect(body).toMatchObject({ qiitaUserId: "", zennUsername: "" });
  });

  it("returns what the admin API stored, with the words and the dictionary in order", async () => {
    await api.db.batch([
      api.db.prepare(
        "UPDATE settings SET qiita_user_id = 'example-q', zenn_username = 'example-z'",
      ),
      api.db.prepare("DELETE FROM included_pos WHERE pos = '形状詞'"),
      api.db.prepare("INSERT INTO included_pos (pos) VALUES ('副詞')"),
      api.db.prepare(
        "INSERT INTO excluded_words (word) VALUES ('こと'), ('もの'), ('ため')",
      ),
      api.db.prepare(
        "INSERT INTO user_dictionary (surface, reading, normalized_form, pos) VALUES ('架空語', 'カクウゴ', '架空語', 'proper'), ('Alpha Beta', 'アルファベータ', 'Alpha Beta', 'common')",
      ),
    ]);

    const { body } = await api.internal("GET", "/analysis-config");

    expect(body).toEqual({
      qiitaUserId: "example-q",
      zennUsername: "example-z",
      includedPos: ["名詞", "動詞", "形容詞", "副詞"],
      excludedWords: ["こと", "ため", "もの"],
      userDictionary: [
        {
          surface: "Alpha Beta",
          reading: "アルファベータ",
          normalizedForm: "Alpha Beta",
          pos: "common",
        },
        {
          surface: "架空語",
          reading: "カクウゴ",
          normalizedForm: "架空語",
          pos: "proper",
        },
      ],
    });
  });
});
