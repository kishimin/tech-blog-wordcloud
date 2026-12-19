import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { HarnessPool } from "./support/harness";
import type { Harness } from "./support/harness";

vi.setConfig({ testTimeout: 120_000, hookTimeout: 60_000 });

const pool = new HarnessPool();
let api: Harness;

beforeEach(async () => {
  api = await pool.start("2026-03-10T18:00:00Z");
});

afterAll(async () => {
  await pool.dispose();
});

type Word = [string, number];

function article(
  source: "qiita" | "zenn",
  sourceId: string,
  publishedAt: string,
) {
  return {
    source,
    sourceId,
    title: `架空の記事 ${sourceId}`,
    url: `https://${source}.example.com/articles/${sourceId}`,
    publishedAt,
  };
}

function unit(
  type: string,
  key: string,
  label: string,
  words: Word[],
  articleCount = 1,
) {
  return {
    type,
    key,
    label,
    stats: {
      articleCount,
      totalTokens: words.reduce((sum, [, count]) => sum + count, 0),
      distinctTokens: words.length,
    },
    words,
  };
}

function results(runId: number, overrides: Record<string, unknown> = {}) {
  return {
    runId,
    analyzedAt: "2026-03-10T17:30:00Z",
    failedSources: [],
    articles: [article("qiita", "q1", "2025-04-01T00:00:00Z")],
    units: [
      unit("all", "all", "全記事", [["設計", 3]]),
      unit("article", "qiita:q1", "架空の記事 q1", [["設計", 3]]),
    ],
    ...overrides,
  };
}

/** Differs from `results` in every field, so that a body that gets stored cannot go unnoticed. */
function different(runId: number) {
  return results(runId, {
    analyzedAt: "2026-03-11T00:00:00Z",
    articles: [article("zenn", "z9", "2020-06-01T00:00:00Z")],
    units: [
      unit("all", "all", "別の全記事", [["別", 9]]),
      unit("source", "zenn", "別のZenn", [["別", 9]]),
      unit("year", "2020", "2020年", [["別", 9]]),
      unit("article", "zenn:z9", "別の記事", [["別", 9]]),
    ],
  });
}

async function startRun(): Promise<number> {
  await api.addRun("manual");
  return (await api.claimRun()).runId;
}

async function put(body: unknown) {
  return api.internal("PUT", "/results", body);
}

async function stored() {
  return {
    articles: await api.rows(
      "SELECT source, source_id, title, url, published_at FROM articles ORDER BY source, source_id",
    ),
    clouds: await api.rows(
      "SELECT unit_type, unit_key, label, article_count, total_tokens, distinct_tokens, words, analyzed_at FROM clouds ORDER BY unit_type, unit_key",
    ),
  };
}

describe("PUT /api/internal/results", () => {
  it("stores the articles and the units, with the words in the order of the design", async () => {
    const runId = await startRun();

    const reply = await put(
      results(runId, {
        units: [
          unit("all", "all", "全記事", [
            ["b", 1],
            ["a", 1],
            ["c", 7],
          ]),
        ],
      }),
    );

    expect(reply.status).toBe(204);
    expect(reply.body).toBeUndefined();
    expect(await stored()).toEqual({
      articles: [
        {
          source: "qiita",
          source_id: "q1",
          title: "架空の記事 q1",
          url: "https://qiita.example.com/articles/q1",
          published_at: "2025-04-01T00:00:00.000Z",
        },
      ],
      clouds: [
        {
          unit_type: "all",
          unit_key: "all",
          label: "全記事",
          article_count: 1,
          total_tokens: 9,
          distinct_tokens: 3,
          words: '[["c",7],["a",1],["b",1]]',
          analyzed_at: "2026-03-10T17:30:00.000Z",
        },
      ],
    });
  });

  it("leaves the run in progress, because finish ends it", async () => {
    const runId = await startRun();

    await put(results(runId));

    expect(await api.statusOf(runId)).toBe("in_progress");
  });

  describe("a run that is not in progress", () => {
    async function expectConflict(runId: number) {
      const before = await stored();

      const reply = await put(different(runId));

      expect(reply.status).toBe(409);
      expect(reply.body).toMatchObject({ error: { code: "conflict" } });
      expect(await stored()).toEqual(before);
    }

    it("answers 409 and changes nothing for a run that does not exist", async () => {
      await put(results(await startRun()));

      await expectConflict(999);
    });

    it.each(["success", "failure"] as const)(
      "answers 409 and changes nothing for a run that finished as %s",
      async (status) => {
        const first = await startRun();
        await put(results(first));
        await api.finish(first, status);
        const next = await startRun();
        await api.finish(next, status);

        await expectConflict(next);
      },
    );

    it("answers 409 for a run that was given up after 30 minutes, when a later run holds the results", async () => {
      const lost = await startRun();
      api.advanceMinutes(31);
      await api.addRun("settings");
      const later = (await api.claimRun()).runId;
      await put(
        results(later, { units: [unit("all", "all", "新", [["新", 1]])] }),
      );

      const before = await stored();

      const reply = await put(different(lost));

      expect(reply.status).toBe(409);
      expect((await stored()).clouds).toMatchObject([{ label: "新" }]);
      expect(await stored()).toEqual(before);
    });

    it("never half-applies a registration that races with finish", async () => {
      const runId = await startRun();

      const [registered, finished] = await Promise.all([
        put(results(runId)),
        api.finish(runId, "failure"),
      ]);

      expect(finished.status).toBe(204);
      const { articles, clouds } = await stored();
      // Whichever came first, the registration is whole or it left nothing.
      expect({
        status: registered.status,
        rows: [articles.length, clouds.length],
      }).toEqual(
        registered.status === 204
          ? { status: 204, rows: [1, 2] }
          : { status: 409, rows: [0, 0] },
      );
    });
  });

  describe("a body that breaks the contract", () => {
    it("answers 400 validation_failed without repeating the body, and changes nothing", async () => {
      const runId = await startRun();
      await put(results(runId));
      const before = await stored();

      const reply = await put(
        results(runId, {
          articles: [
            {
              ...article("qiita", "q9", "2025-04-01T00:00:00Z"),
              url: "http://leak.example.com/",
            },
          ],
        }),
      );

      expect(reply.status).toBe(400);
      expect(reply.body).toMatchObject({
        error: { code: "validation_failed" },
      });
      expect(JSON.stringify(reply.body)).not.toContain("leak.example.com");
      expect(await stored()).toEqual(before);
    });

    it.each([
      {
        name: "an article of a failed source",
        body: (runId: number) =>
          results(runId, {
            failedSources: ["qiita"],
            units: [unit("all", "all", "全記事", [["設計", 3]])],
          }),
      },
      {
        name: "the unit of a failed source",
        body: (runId: number) =>
          results(runId, {
            failedSources: ["qiita"],
            articles: [],
            units: [unit("source", "qiita", "Qiita", [["設計", 3]])],
          }),
      },
      {
        name: "the article unit of a failed source",
        body: (runId: number) =>
          results(runId, { failedSources: ["qiita"], articles: [] }),
      },
    ])("answers 400 for $name", async ({ body }) => {
      const runId = await startRun();

      expect((await put(body(runId))).status).toBe(400);
      expect(await stored()).toEqual({ articles: [], clouds: [] });
    });

    it("answers 400 for a body of more than 10 MB, and changes nothing", async () => {
      const runId = await startRun();
      const padding = " ".repeat(10 * 1024 * 1024);

      const reply = await api.send("PUT", "/api/internal/results", {
        authorization: `Bearer ${await api.token()}`,
        body: `${JSON.stringify(results(runId))}${padding}`,
      });

      expect(reply.status).toBe(400);
      expect(reply.body).toMatchObject({
        error: { code: "validation_failed" },
      });
      expect(await stored()).toEqual({ articles: [], clouds: [] });
    });

    it("accepts a body of exactly 10 MB", async () => {
      const runId = await startRun();
      const text = JSON.stringify(results(runId));
      const padding = " ".repeat(
        10 * 1024 * 1024 - new TextEncoder().encode(text).length,
      );

      const reply = await api.send("PUT", "/api/internal/results", {
        authorization: `Bearer ${await api.token()}`,
        body: `${text}${padding}`,
      });

      expect(reply.status).toBe(204);
    });
  });

  describe("when a source failed", () => {
    const first = (runId: number) =>
      results(runId, {
        articles: [
          article("qiita", "q-old", "2023-05-01T00:00:00Z"),
          article("qiita", "q-kept", "2025-04-01T00:00:00Z"),
          article("zenn", "z-2024", "2023-12-31T16:00:00Z"),
          article("zenn", "z-2025", "2025-03-01T00:00:00Z"),
        ],
        units: [
          unit("all", "all", "全記事", [["設計", 9]], 4),
          unit("source", "qiita", "Qiita", [["設計", 5]], 2),
          unit("source", "zenn", "Zenn", [["設計", 4]], 2),
          unit("year", "2023", "2023年", [["設計", 1]]),
          unit("year", "2024", "2024年", [["設計", 2]]),
          unit("year", "2025", "2025年", [["設計", 6]], 2),
          unit("article", "qiita:q-old", "q-old", [["設計", 1]]),
          unit("article", "qiita:q-kept", "q-kept", [["設計", 4]]),
          unit("article", "zenn:z-2024", "z-2024", [["設計", 2]]),
          unit("article", "zenn:z-2025", "z-2025", [["設計", 2]]),
        ],
      });

    async function registerFirstThenSecond(second: Record<string, unknown>) {
      await api.addRun("manual");
      const one = await api.claimRun();
      await put(first(one.runId));
      await api.finish(one.runId, "success");
      api.advanceMinutes(10);
      await api.addRun("manual");
      const two = await api.claimRun();
      const reply = await put({ runId: two.runId, ...second });
      expect(reply.status).toBe(204);
      return (await stored()).clouds.map(
        (row) =>
          `${String(row.unit_type)}/${String(row.unit_key)}=${String(row.label)}`,
      );
    }

    it("keeps the units made only of its articles, replaces the rest, and drops what is gone", async () => {
      const kept = await registerFirstThenSecond({
        analyzedAt: "2026-03-10T18:00:00Z",
        failedSources: ["zenn"],
        articles: [article("qiita", "q-kept", "2025-04-01T00:00:00Z")],
        units: [
          unit("all", "all", "全記事(新)", [["配信", 1]]),
          unit("source", "qiita", "Qiita(新)", [["配信", 1]]),
          unit("year", "2025", "2025年(新)", [["配信", 1]]),
          unit("article", "qiita:q-kept", "q-kept(新)", [["配信", 1]]),
        ],
      });

      expect(kept.toSorted()).toEqual(
        [
          "all/all=全記事(新)",
          "source/qiita=Qiita(新)",
          "source/zenn=Zenn",
          "year/2024=2024年",
          "year/2025=2025年(新)",
          "article/qiita:q-kept=q-kept(新)",
          "article/zenn:z-2024=z-2024",
          "article/zenn:z-2025=z-2025",
        ].toSorted(),
      );
      expect((await stored()).articles.map((a) => a.source_id)).toEqual([
        "q-kept",
        "z-2024",
        "z-2025",
      ]);
    });

    it("drops a year that held articles of the successful source too, when the new body has no such year", async () => {
      const kept = await registerFirstThenSecond({
        analyzedAt: "2026-03-10T18:00:00Z",
        failedSources: ["zenn"],
        articles: [],
        units: [],
      });

      expect(kept.toSorted()).toEqual(
        [
          "source/zenn=Zenn",
          "year/2024=2024年",
          "article/zenn:z-2024=z-2024",
          "article/zenn:z-2025=z-2025",
        ].toSorted(),
      );
    });

    it("replaces a kept year when the new body brings that year from the other source", async () => {
      // The year 2024 held only a Zenn article, so the failure of Zenn kept it. Qiita now has
      // an article of 2024 too, and the new unit must take the place of the kept one.
      const kept = await registerFirstThenSecond({
        analyzedAt: "2026-03-10T18:00:00Z",
        failedSources: ["zenn"],
        articles: [article("qiita", "q-2024", "2024-03-01T00:00:00Z")],
        units: [
          unit("year", "2024", "2024年(新)", [["配信", 1]]),
          unit("article", "qiita:q-2024", "q-2024", [["配信", 1]]),
        ],
      });

      expect(kept).toContain("year/2024=2024年(新)");
      expect(kept).not.toContain("year/2024=2024年");
      expect(
        await api.rows(
          "SELECT words, analyzed_at FROM clouds WHERE unit_type = 'year' AND unit_key = '2024'",
        ),
      ).toEqual([
        { words: '[["配信",1]]', analyzed_at: "2026-03-10T18:00:00.000Z" },
      ]);
      expect((await stored()).articles.map((a) => a.source_id)).toContain(
        "z-2024",
      );
    });

    it("keeps the units of Qiita when Qiita is the source that failed", async () => {
      const kept = await registerFirstThenSecond({
        analyzedAt: "2026-03-10T18:00:00Z",
        failedSources: ["qiita"],
        articles: [
          article("zenn", "z-2024", "2023-12-31T16:00:00Z"),
          article("zenn", "z-2025", "2025-03-01T00:00:00Z"),
        ],
        units: [
          unit("all", "all", "全記事(新)", [["配信", 1]]),
          unit("source", "zenn", "Zenn(新)", [["配信", 1]]),
          unit("year", "2024", "2024年(新)", [["配信", 1]]),
          unit("year", "2025", "2025年(新)", [["配信", 1]]),
          unit("article", "zenn:z-2024", "z-2024(新)", [["配信", 1]]),
          unit("article", "zenn:z-2025", "z-2025(新)", [["配信", 1]]),
        ],
      });

      expect(kept.toSorted()).toEqual(
        [
          "all/all=全記事(新)",
          "source/qiita=Qiita",
          "source/zenn=Zenn(新)",
          "year/2023=2023年",
          "year/2024=2024年(新)",
          "year/2025=2025年(新)",
          "article/qiita:q-old=q-old",
          "article/qiita:q-kept=q-kept",
          "article/zenn:z-2024=z-2024(新)",
          "article/zenn:z-2025=z-2025(新)",
        ].toSorted(),
      );
      expect((await stored()).articles.map((a) => a.source_id)).toEqual([
        "q-kept",
        "q-old",
        "z-2024",
        "z-2025",
      ]);
    });

    it("keeps the same units when the source fails again in the next run", async () => {
      const again = {
        analyzedAt: "2026-03-10T18:00:00Z",
        failedSources: ["zenn"],
        articles: [article("qiita", "q-kept", "2025-04-01T00:00:00Z")],
        units: [unit("all", "all", "全記事(新)", [["配信", 1]])],
      };
      const afterFirstFailure = await registerFirstThenSecond(again);
      const [running] = await api.rows(
        "SELECT run_id FROM analysis_runs WHERE status = 'in_progress'",
      );
      await api.finish(Number(running?.run_id), "success");
      api.advanceMinutes(10);
      await api.addRun("manual");
      const third = await api.claimRun();

      const reply = await put({ ...again, runId: third.runId });

      expect(reply.status).toBe(204);
      expect(
        (await stored()).clouds.map(
          (row) =>
            `${String(row.unit_type)}/${String(row.unit_key)}=${String(row.label)}`,
        ),
      ).toEqual(afterFirstFailure);
    });

    it("keeps the time of the analysis that made a kept unit", async () => {
      await registerFirstThenSecond({
        analyzedAt: "2026-03-10T18:00:00Z",
        failedSources: ["zenn"],
        articles: [],
        units: [unit("all", "all", "全記事", [["配信", 1]])],
      });

      const times = await api.rows(
        "SELECT unit_key, analyzed_at FROM clouds WHERE unit_type IN ('all', 'source') ORDER BY unit_type",
      );
      expect(times).toEqual([
        { unit_key: "all", analyzed_at: "2026-03-10T18:00:00.000Z" },
        { unit_key: "zenn", analyzed_at: "2026-03-10T17:30:00.000Z" },
      ]);
    });
  });

  describe("at the size of the biggest blog", () => {
    /** 300 articles, each with its own unit of 300 words, and 10 more units: about 310 units. */
    function biggest(runId: number) {
      const articles = Array.from({ length: 300 }, (_, index) =>
        article("qiita", `q${String(index)}`, "2025-04-01T00:00:00Z"),
      );
      const wordsOf = (seed: number): Word[] =>
        Array.from({ length: 300 }, (_, index) => [
          `架空の語${String(seed)}の${String(index)}`,
          300 - index,
        ]);
      const units = [
        unit("all", "all", "全記事", wordsOf(0), 300),
        unit("source", "qiita", "Qiita", wordsOf(1), 300),
        unit("year", "2025", "2025年", wordsOf(2), 300),
        ...articles.map((a, index) =>
          unit("article", `qiita:${a.sourceId}`, a.title, wordsOf(index + 3)),
        ),
      ];
      return results(runId, { articles, units });
    }

    it("registers all of them, in a single batch that stays under the statement limits", async () => {
      const runId = await startRun();
      const batches: number[] = [];
      const bound: unknown[][] = [];
      const counting = {
        prepare: (sql: string) => ({
          // The local D1 does not enforce the limits of the real one, so the values are kept
          // to be measured here. Every statement of a registration binds its values.
          bind: (...values: unknown[]) => {
            bound.push(values);
            return api.db.prepare(sql).bind(...values);
          },
        }),
        batch: (statements: Parameters<typeof api.db.batch>[0]) => {
          batches.push(statements.length);
          return api.db.batch(statements);
        },
      };
      const authorization = `Bearer ${await api.token()}`;

      const reply = await api.send(
        "PUT",
        "/api/internal/results",
        { authorization, body: JSON.stringify(biggest(runId)) },
        { DB: counting },
      );

      expect(reply.status).toBe(204);
      expect(batches).toHaveLength(1);
      // D1 allows 50 queries per invocation on the free plan, and a batch is one of them.
      expect(batches[0]).toBeLessThan(50);
      const texts = bound.flat().filter((value) => typeof value === "string");
      const biggestValue = Math.max(
        ...texts.map((text) => new TextEncoder().encode(text).length),
      );
      // A value of more than 2 MB, or a statement of more than 100 values, fails only in production.
      expect(biggestValue).toBeLessThanOrEqual(2_000_000);
      expect(
        Math.max(...bound.map((values) => values.length)),
      ).toBeLessThanOrEqual(100);
      // Everything does not fit one value, so the rows really were split.
      expect(texts.length).toBeGreaterThan(3);
      const [counts] = await api.rows(
        "SELECT (SELECT COUNT(*) FROM articles) AS articles, (SELECT COUNT(*) FROM clouds) AS clouds, (SELECT MIN(json_array_length(words)) FROM clouds) AS shortest",
      );
      expect(counts).toEqual({ articles: 300, clouds: 303, shortest: 300 });
    });
  });
});
