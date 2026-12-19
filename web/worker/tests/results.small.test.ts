import { describe, expect, it } from "vitest";
import { parseResults } from "../src/results";

type Body = Record<string, unknown>;

const article = {
  source: "qiita",
  sourceId: "q1",
  title: "架空の記事",
  url: "https://qiita.example.com/q1",
  publishedAt: "2025-04-01T00:00:00Z",
};

const unit = {
  type: "all",
  key: "all",
  label: "全記事",
  stats: { articleCount: 1, totalTokens: 5, distinctTokens: 2 },
  words: [
    ["設計", 3],
    ["試験", 2],
  ],
};

const valid: Body = {
  runId: 12,
  analyzedAt: "2026-03-10T17:30:00Z",
  failedSources: [],
  articles: [article],
  units: [unit],
};

function parse(body: unknown) {
  return parseResults(typeof body === "string" ? body : JSON.stringify(body));
}

function without(value: Body, key: string): Body {
  return Object.fromEntries(Object.entries(value).filter(([k]) => k !== key));
}

function words(count: number): [string, number][] {
  return Array.from({ length: count }, (_, index) => [`語${String(index)}`, 1]);
}

describe("parseResults", () => {
  it("reads a valid body", () => {
    const parsed = parse(valid);

    expect(parsed).toEqual({
      ok: true,
      results: {
        runId: 12,
        analyzedAt: "2026-03-10T17:30:00.000Z",
        failedSources: [],
        articles: [{ ...article, publishedAt: "2025-04-01T00:00:00.000Z" }],
        units: [
          {
            type: "all",
            key: "all",
            label: "全記事",
            articleCount: 1,
            totalTokens: 5,
            distinctTokens: 2,
            words: unit.words,
          },
        ],
      },
    });
  });

  it("accepts empty lists, and exactly 300 words in a unit", () => {
    expect(
      parse({ ...valid, failedSources: [], articles: [], units: [] }).ok,
    ).toBe(true);
    expect(
      parse({ ...valid, units: [{ ...unit, words: words(300) }] }).ok,
    ).toBe(true);
    expect(parse({ ...valid, units: [{ ...unit, words: [] }] }).ok).toBe(true);
  });

  it("returns the words of a unit in the order of docs/design.md 3.2", () => {
    const parsed = parse({
      ...valid,
      units: [
        {
          ...unit,
          words: [
            ["b", 1],
            ["a", 1],
            ["c", 7],
          ],
        },
      ],
    });

    expect(parsed.ok && parsed.results.units[0]?.words).toEqual([
      ["c", 7],
      ["a", 1],
      ["b", 1],
    ]);
  });

  it("keeps each failed source once", () => {
    const parsed = parse({ ...valid, failedSources: ["zenn", "zenn"] });

    expect(parsed.ok && parsed.results.failedSources).toEqual(["zenn"]);
  });

  it("ignores a field that the contract does not name", () => {
    expect(parse({ ...valid, extra: true }).ok).toBe(true);
  });

  it("keeps a year unit and the all unit when a source failed", () => {
    const parsed = parse({
      ...valid,
      failedSources: ["zenn"],
      units: [unit, { ...unit, type: "year", key: "2025", label: "2025年" }],
    });

    expect(
      parsed.ok && parsed.results.units.map(({ type, key }) => [type, key]),
    ).toEqual([
      ["all", "all"],
      ["year", "2025"],
    ]);
  });

  const broken: { name: string; body: unknown }[] = [
    { name: "text that is not JSON", body: JSON.stringify(valid).slice(0, -1) },
    { name: "a JSON text that is not an object", body: "[]" },
    { name: "null", body: "null" },
    ...["runId", "analyzedAt", "failedSources", "articles", "units"].map(
      (key) => ({ name: `no ${key}`, body: without(valid, key) }),
    ),
    { name: "a runId that is not an integer", body: { ...valid, runId: 1.5 } },
    { name: "a runId of text", body: { ...valid, runId: "12" } },
    {
      name: "301 words in a unit",
      body: { ...valid, units: [{ ...unit, words: words(301) }] },
    },
    {
      name: "an analyzedAt with an offset",
      body: { ...valid, analyzedAt: "2026-03-10T17:30:00+09:00" },
    },
    {
      name: "an analyzedAt without a time zone",
      body: { ...valid, analyzedAt: "2026-03-10T17:30:00" },
    },
    {
      name: "an analyzedAt that is no date",
      body: { ...valid, analyzedAt: "2026-02-31T00:00:00Z" },
    },
    {
      name: "a failed source that is not qiita or zenn",
      body: { ...valid, failedSources: ["note"] },
    },
    ...["source", "sourceId", "title", "url", "publishedAt"].map((key) => ({
      name: `an article without ${key}`,
      body: { ...valid, articles: [without(article, key)] },
    })),
    {
      name: "an article of another source",
      body: { ...valid, articles: [{ ...article, source: "note" }] },
    },
    {
      name: "an article whose url is not https",
      body: {
        ...valid,
        articles: [{ ...article, url: "http://qiita.example.com/q1" }],
      },
    },
    {
      name: "an article whose publishedAt has an offset",
      body: {
        ...valid,
        articles: [{ ...article, publishedAt: "2025-04-01T09:00:00+09:00" }],
      },
    },
    {
      name: "the same article twice",
      body: { ...valid, articles: [article, { ...article, title: "別題" }] },
    },
    ...["type", "key", "label", "stats", "words"].map((key) => ({
      name: `a unit without ${key}`,
      body: { ...valid, units: [without(unit, key)] },
    })),
    ...["articleCount", "totalTokens", "distinctTokens"].map((key) => ({
      name: `stats without ${key}`,
      body: {
        ...valid,
        units: [{ ...unit, stats: without(unit.stats, key) }],
      },
    })),
    ...["articleCount", "totalTokens", "distinctTokens"].map((key) => ({
      name: `a negative ${key}`,
      body: {
        ...valid,
        units: [{ ...unit, stats: { ...unit.stats, [key]: -1 } }],
      },
    })),
    {
      name: "a fractional count",
      body: {
        ...valid,
        units: [{ ...unit, stats: { ...unit.stats, totalTokens: 1.5 } }],
      },
    },
    {
      name: "a frequency that is not a number",
      body: { ...valid, units: [{ ...unit, words: [["設計", "3"]] }] },
    },
    {
      name: "a negative frequency",
      body: { ...valid, units: [{ ...unit, words: [["設計", -1]] }] },
    },
    {
      name: "a fractional frequency",
      body: { ...valid, units: [{ ...unit, words: [["設計", 0.5]] }] },
    },
    {
      name: "a word entry of three items",
      body: { ...valid, units: [{ ...unit, words: [["設計", 1, 2]] }] },
    },
    {
      name: "a unit of another type",
      body: { ...valid, units: [{ ...unit, type: "decade", key: "2020" }] },
    },
    {
      name: "the all unit under another key",
      body: { ...valid, units: [{ ...unit, key: "everything" }] },
    },
    {
      name: "a source unit of another source",
      body: { ...valid, units: [{ ...unit, type: "source", key: "note" }] },
    },
    {
      name: "a year unit that is not four digits",
      body: { ...valid, units: [{ ...unit, type: "year", key: "25" }] },
    },
    {
      name: "an article unit without a source prefix",
      body: { ...valid, units: [{ ...unit, type: "article", key: "q1" }] },
    },
    {
      name: "an article unit of another source",
      body: { ...valid, units: [{ ...unit, type: "article", key: "note:q1" }] },
    },
    {
      name: "an article unit with an empty id",
      body: { ...valid, units: [{ ...unit, type: "article", key: "qiita:" }] },
    },
    { name: "the same unit twice", body: { ...valid, units: [unit, unit] } },
    {
      name: "an article of a failed source",
      body: {
        ...valid,
        failedSources: ["qiita"],
        articles: [article],
      },
    },
    {
      name: "the unit of a failed source",
      body: {
        ...valid,
        failedSources: ["qiita"],
        articles: [],
        units: [{ ...unit, type: "source", key: "qiita" }],
      },
    },
    {
      name: "the article unit of a failed source",
      body: {
        ...valid,
        failedSources: ["qiita"],
        articles: [],
        units: [{ ...unit, type: "article", key: "qiita:q1" }],
      },
    },
  ];

  it.each(broken)("refuses $name", ({ body }) => {
    const parsed = parse(body);

    expect(parsed.ok).toBe(false);
  });

  it("names where the body breaks the contract, without echoing its values", () => {
    const parsed = parse({
      ...valid,
      articles: [{ ...article, url: "http://secret.example.com/" }],
    });

    expect(parsed).toMatchObject({ ok: false });
    const message = parsed.ok ? "" : parsed.message;
    expect(message).toContain("articles");
    expect(message).not.toContain("secret.example.com");
  });
});
