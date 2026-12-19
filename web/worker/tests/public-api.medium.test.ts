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

function unit(type: string, key: string, label: string, words: Word[]) {
  return {
    type,
    key,
    label,
    stats: {
      articleCount: 1,
      totalTokens: words.reduce((sum, [, count]) => sum + count, 0),
      distinctTokens: words.length,
    },
    words,
  };
}

const ARTICLES = [
  article("zenn", "z-middle", "2024-06-01T00:00:00Z"),
  article("qiita", "q-newest", "2025-08-01T00:00:00Z"),
  article("qiita", "q-oldest", "2023-01-01T00:00:00Z"),
];

/** Registers the units in a deliberately jumbled order. */
async function register(analyzedAt = "2026-03-10T17:30:00Z") {
  await api.addRun("manual");
  const { runId } = await api.claimRun();
  const reply = await api.internal("PUT", "/results", {
    runId,
    analyzedAt,
    failedSources: [],
    articles: ARTICLES,
    units: [
      unit("article", "qiita:q-oldest", "q-oldest", [["古", 1]]),
      unit("year", "2023", "2023年", [["古", 1]]),
      unit("source", "zenn", "Zenn", [["中", 2]]),
      unit("article", "zenn:z-middle", "z-middle", [["中", 2]]),
      unit("year", "2025", "2025年", [["新", 3]]),
      unit("all", "all", "全記事", [
        ["古", 1],
        ["新", 3],
        ["中", 2],
      ]),
      unit("year", "2024", "2024年", [["中", 2]]),
      unit("source", "qiita", "Qiita", [["新", 3]]),
      unit("article", "qiita:q-newest", "q-newest", [["新", 3]]),
    ],
  });
  expect(reply.status).toBe(204);
  await api.finish(runId, "success");
}

function listOf(body: unknown): { type: string; key: string }[] {
  if (typeof body !== "object" || body === null || !("units" in body)) {
    throw new Error("no units");
  }
  const units: unknown = body.units;
  if (!Array.isArray(units)) {
    throw new Error("units is not a list");
  }
  return units.map((entry: { type: string; key: string }) => entry);
}

describe("GET /api/public/units", () => {
  it("lists the all unit, the sources, the years, then the articles newest first", async () => {
    await register();

    const { body } = await api.send("GET", "/api/public/units");

    expect(listOf(body).map(({ type, key }) => `${type}/${key}`)).toEqual([
      "all/all",
      "source/qiita",
      "source/zenn",
      "year/2025",
      "year/2024",
      "year/2023",
      "article/qiita:q-newest",
      "article/zenn:z-middle",
      "article/qiita:q-oldest",
    ]);
  });

  it("gives an article its URL and publication date, and no other unit", async () => {
    await register();

    const { body } = await api.send("GET", "/api/public/units");

    expect(body).toMatchObject({
      analyzedAt: "2026-03-10T17:30:00.000Z",
      units: [
        { type: "all", key: "all", label: "全記事", articleCount: 1 },
        { type: "source", key: "qiita", label: "Qiita", articleCount: 1 },
        { type: "source", key: "zenn" },
        { type: "year", key: "2025", label: "2025年" },
        { type: "year", key: "2024" },
        { type: "year", key: "2023" },
        {
          type: "article",
          key: "qiita:q-newest",
          label: "q-newest",
          articleCount: 1,
          url: "https://qiita.example.com/articles/q-newest",
          publishedAt: "2025-08-01T00:00:00.000Z",
        },
        { type: "article", key: "zenn:z-middle" },
        { type: "article", key: "qiita:q-oldest" },
      ],
    });
    for (const entry of listOf(body).slice(0, 6)) {
      expect(entry).not.toHaveProperty("url");
      expect(entry).not.toHaveProperty("publishedAt");
    }
  });

  it("is cacheable for 5 minutes, and says it is JSON in UTF-8", async () => {
    await register();

    const { headers } = await api.send("GET", "/api/public/units");

    expect(headers.get("Cache-Control")).toBe("public, max-age=300");
    expect(headers.get("Content-Type")).toBe("application/json; charset=utf-8");
  });

  it("is cacheable before any analysis too", async () => {
    const { headers } = await api.send("GET", "/api/public/units");

    expect(headers.get("Cache-Control")).toBe("public, max-age=300");
  });

  it("needs no token", async () => {
    await register();

    expect((await api.send("GET", "/api/public/units")).status).toBe(200);
  });
});

describe("GET /api/public/units/:type/:key", () => {
  it("returns the statistics, the time of the analysis and the words", async () => {
    await register();

    const { status, body, headers } = await api.send(
      "GET",
      "/api/public/units/all/all",
    );

    expect(status).toBe(200);
    expect(body).toEqual({
      type: "all",
      key: "all",
      label: "全記事",
      stats: { articleCount: 1, totalTokens: 6, distinctTokens: 3 },
      analyzedAt: "2026-03-10T17:30:00.000Z",
      words: [
        ["新", 3],
        ["中", 2],
        ["古", 1],
      ],
    });
    expect(headers.get("Cache-Control")).toBe("public, max-age=300");
  });

  it("finds an article by its URL-encoded key", async () => {
    await register();

    const { status, body } = await api.send(
      "GET",
      "/api/public/units/article/zenn%3Az-middle",
    );

    expect(status).toBe(200);
    expect(body).toMatchObject({ type: "article", key: "zenn:z-middle" });
  });

  it.each([
    "/api/public/units/all/other",
    "/api/public/units/year/1999",
    "/api/public/units/decade/2020",
    "/api/public/units/article/qiita:missing",
  ])("answers 404 for %s, and does not let it be cached", async (path) => {
    await register();

    const { status, body, headers } = await api.send("GET", path);

    expect(status).toBe(404);
    expect(body).toEqual({
      error: { code: "not_found", message: "not found" },
    });
    expect(headers.get("Cache-Control")).not.toBe("public, max-age=300");
  });

  it("serves the time of the latest analysis for a unit that an earlier one made", async () => {
    await register("2026-03-10T10:00:00Z");
    api.advanceMinutes(60);
    await api.addRun("manual");
    const { runId } = await api.claimRun();
    await api.internal("PUT", "/results", {
      runId,
      analyzedAt: "2026-03-10T19:00:00Z",
      failedSources: ["zenn"],
      articles: [],
      units: [unit("all", "all", "全記事", [["新", 3]])],
    });

    const list = await api.send("GET", "/api/public/units");
    const kept = await api.send("GET", "/api/public/units/source/zenn");

    expect(list.body).toMatchObject({ analyzedAt: "2026-03-10T19:00:00.000Z" });
    expect(kept.body).toMatchObject({ analyzedAt: "2026-03-10T10:00:00.000Z" });
  });
});
