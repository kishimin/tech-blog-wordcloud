/**
 * Acceptance test for Issue #3: the D1 tables, the internal API and the public API.
 *
 * Each `describe` is one acceptance criterion, numbered in the order of the Issue. Every
 * article, word and URL is made up.
 */
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { instant, isObject, TestBed, VALID_CLAIMS } from "./worker_api_support";
import type { Harness, JsonObject, Reason } from "./worker_api_support";

// Starting the local D1 can take longer than Vitest's defaults on a busy machine.
vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

/** 3:00 JST: no daily run is due, so `claim` depends only on what a test queues. */
const BEFORE_DAILY_RUN = "2026-03-10T18:00:00Z";

const testBed = new TestBed();
let api: Harness;

beforeEach(async () => {
  api = await testBed.start(BEFORE_DAILY_RUN);
});

afterAll(async () => {
  await testBed.stop();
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
  type: "all" | "source" | "year" | "article",
  key: string,
  label: string,
  articleCount: number,
  words: Word[],
) {
  const totalTokens = words.reduce((sum, [, count]) => sum + count, 0);
  return {
    type,
    key,
    label,
    stats: { articleCount, totalTokens, distinctTokens: words.length },
    words,
  };
}

interface Results {
  [name: string]: unknown;
  articles: ReturnType<typeof article>[];
  units: ReturnType<typeof unit>[];
}

const FIRST_ANALYZED_AT = "2026-03-10T17:30:00Z";
const SECOND_ANALYZED_AT = "2026-03-10T17:45:00Z";

/**
 * 2023 has only a Qiita article, 2024 only a Zenn one, and 2025 both. The article of 2024 was
 * published on 2023-12-31 in UTC: the year of an article is taken in Japan time.
 */
const FIRST: Results = {
  analyzedAt: FIRST_ANALYZED_AT,
  failedSources: [],
  articles: [
    article("qiita", "q-old", "2023-05-01T00:00:00Z"),
    article("qiita", "q-kept", "2025-04-01T00:00:00Z"),
    article("zenn", "z-new-year", "2023-12-31T16:00:00Z"),
    article("zenn", "z-spring", "2025-03-01T00:00:00Z"),
  ],
  units: [
    unit("all", "all", "全記事", 4, [
      ["設計", 9],
      ["試験", 4],
    ]),
    unit("source", "qiita", "Qiita", 2, [["設計", 5]]),
    unit("source", "zenn", "Zenn", 2, [
      ["設計", 4],
      ["試験", 4],
    ]),
    unit("year", "2023", "2023年", 1, [["設計", 2]]),
    unit("year", "2024", "2024年", 1, [["試験", 4]]),
    unit("year", "2025", "2025年", 2, [["設計", 7]]),
    unit("article", "qiita:q-old", "架空の記事 q-old", 1, [["設計", 2]]),
    unit("article", "qiita:q-kept", "架空の記事 q-kept", 1, [["設計", 3]]),
    unit("article", "zenn:z-new-year", "架空の記事 z-new-year", 1, [
      ["試験", 4],
    ]),
    unit("article", "zenn:z-spring", "架空の記事 z-spring", 1, [["設計", 4]]),
  ],
};

/** The next analysis: `q-old` and every Zenn article are gone, and `q-added` is new. */
const SECOND: Results = {
  analyzedAt: SECOND_ANALYZED_AT,
  failedSources: [],
  articles: [
    article("qiita", "q-kept", "2025-04-01T00:00:00Z"),
    article("qiita", "q-added", "2025-06-01T00:00:00Z"),
  ],
  units: [
    unit("all", "all", "全記事", 2, [["配信", 8]]),
    unit("source", "qiita", "Qiita", 2, [["配信", 8]]),
    unit("year", "2025", "2025年", 2, [["配信", 8]]),
    unit("article", "qiita:q-kept", "架空の記事 q-kept", 1, [["配信", 6]]),
    unit("article", "qiita:q-added", "架空の記事 q-added", 1, [["配信", 2]]),
  ],
};

function nameOf({ type, key }: { type: string; key: string }): string {
  return `${type}/${key}`;
}

/** Expects the public API to serve each of `names` as `results` registered it. */
async function expectUnits(names: string[], results: Results): Promise<void> {
  const { units } = await api.listUnits();
  for (const name of names) {
    const expected = results.units.find((sent) => nameOf(sent) === name);
    if (expected === undefined) {
      throw new Error(`the test data has no unit ${name}`);
    }
    const { type, key, label, stats, words } = expected;
    expect(units.get(name), `${name} in the list`).toMatchObject({
      type,
      key,
      label,
      articleCount: stats.articleCount,
    });
    const read = await api.getUnit(name);
    expect(read.status, `GET ${name}`).toBe(200);
    expect(read.body, `GET ${name}`).toMatchObject({
      type,
      key,
      label,
      stats,
      words,
    });
  }
}

/** Expects each listed article unit to carry its article's own URL and date. */
async function expectArticles(
  names: string[],
  results: Results,
): Promise<void> {
  const { units } = await api.listUnits();
  for (const name of names) {
    const expected = results.articles.find(
      ({ source, sourceId }) => `article/${source}:${sourceId}` === name,
    );
    if (expected === undefined) {
      throw new Error(`the test data has no article ${name}`);
    }
    const listed = units.get(name);
    expect(listed?.url, name).toBe(expected.url);
    expect(instant(listed?.publishedAt), name).toBe(
      instant(expected.publishedAt),
    );
  }
}

async function expectGone(names: string[]): Promise<void> {
  const { units } = await api.listUnits();
  for (const name of names) {
    expect([...units.keys()], "the list").not.toContain(name);
    expect((await api.getUnit(name)).status, `GET ${name}`).toBe(404);
  }
}

describe("AC1: the configuration right after the migrations", () => {
  it("has no accounts, the four parts of speech, no excluded words and no user dictionary", async () => {
    const { status, body } = await api.internal("GET", "/analysis-config");

    expect(status).toBe(200);
    expect(body).toMatchObject({ excludedWords: [], userDictionary: [] });
    const config = isObject(body) ? body : {};
    // Either form means "not set".
    expect(["", null]).toContain(config.qiitaUserId);
    expect(["", null]).toContain(config.zennUsername);
    const pos = config.includedPos;
    expect(Array.isArray(pos) ? pos.toSorted() : pos).toEqual(
      ["名詞", "動詞", "形容詞", "形状詞"].toSorted(),
    );
  });
});

describe("AC2: the internal API accepts only the workflow's OIDC token", () => {
  interface Route {
    name: string;
    method: string;
    success: number;
    writes: boolean;
    /** Puts the database where the request would succeed, and returns the request. */
    prepare: () => Promise<{ path: string; body?: string }>;
  }

  async function claimQueued(): Promise<number> {
    await api.addRun("manual");
    return (await api.claimRun()).runId;
  }

  const routes: Route[] = [
    {
      name: "POST analysis-runs/claim",
      method: "POST",
      success: 200,
      writes: true,
      prepare: async () => {
        await api.addRun("manual");
        return {
          path: "/api/internal/analysis-runs/claim",
          body: JSON.stringify({
            githubRunUrl:
              "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/456",
          }),
        };
      },
    },
    {
      name: "POST analysis-runs/:runId/finish",
      method: "POST",
      success: 204,
      writes: true,
      prepare: async () => ({
        path: `/api/internal/analysis-runs/${String(await claimQueued())}/finish`,
        body: JSON.stringify({ status: "success" }),
      }),
    },
    {
      name: "GET analysis-config",
      method: "GET",
      success: 200,
      writes: false,
      prepare: () => Promise.resolve({ path: "/api/internal/analysis-config" }),
    },
    {
      name: "PUT results",
      method: "PUT",
      success: 204,
      writes: true,
      prepare: async () => ({
        path: "/api/internal/results",
        body: JSON.stringify({ ...SECOND, runId: await claimQueued() }),
      }),
    },
  ];

  const refused: { name: string; token: () => Promise<string | undefined> }[] =
    [
      {
        name: "no Authorization header",
        token: () => Promise.resolve(undefined),
      },
      {
        name: "a signature by another key",
        token: () => api.token({ untrustedKey: true }),
      },
      {
        name: "another iss",
        token: () =>
          api.token({ claims: { iss: "https://issuer.example.com" } }),
      },
      {
        name: "another aud",
        token: () => api.token({ claims: { aud: "another-audience" } }),
      },
      {
        name: "another repository",
        token: () =>
          api.token({
            claims: { repository: `${VALID_CLAIMS.repository}-fork` },
          }),
      },
      {
        name: "the workflow_ref of another workflow",
        token: () =>
          api.token({
            claims: {
              workflow_ref: VALID_CLAIMS.workflow_ref.replace(
                "analyze.yml",
                "other.yml",
              ),
            },
          }),
      },
      {
        name: "the workflow_ref of another branch",
        token: () =>
          api.token({
            claims: {
              workflow_ref: VALID_CLAIMS.workflow_ref.replace(
                "refs/heads/main",
                "refs/heads/topic",
              ),
            },
          }),
      },
      {
        name: "an expired token",
        token: () => api.token({ expired: true }),
      },
    ];

  describe.each(routes)("$name", ({ method, success, writes, prepare }) => {
    it("control: succeeds with a valid token", async () => {
      await api.analyze(FIRST);
      const { path, ...content } = await prepare();
      const before = await api.snapshot();

      const { status } = await api.send(method, path, {
        ...content,
        authorization: `Bearer ${await api.token()}`,
      });

      expect(status).toBe(success);
      if (writes) {
        expect(await api.snapshot()).not.toEqual(before);
      }
    });

    it.each(refused)(
      "returns 401 and changes nothing for $name",
      async ({ token }) => {
        await api.analyze(FIRST);
        const { path, ...content } = await prepare();
        const before = await api.snapshot();
        const sent = await token();

        const { status } = await api.send(method, path, {
          ...content,
          authorization: sent === undefined ? undefined : `Bearer ${sent}`,
        });

        expect(status).toBe(401);
        expect(await api.snapshot()).toEqual(before);
      },
    );
  });
});

describe("AC3: claim hands over the queued requests", () => {
  it("returns 200 with a runId and every queued reason, and puts them in progress", async () => {
    const done = await api.addRun(
      "schedule",
      "2026-03-09T21:05:00Z",
      "success",
    );
    const manual = await api.addRun("manual");
    const settings = await api.addRun("settings");

    const { status, body } = await api.claim();

    expect(status).toBe(200);
    const claimed = isObject(body) ? body : {};
    expect(claimed.runId).toBeTypeOf("number");
    const reasons = claimed.reasons;
    expect(new Set(Array.isArray(reasons) ? reasons : [])).toEqual(
      new Set(["manual", "settings"]),
    );
    expect(await api.runs()).toEqual([
      { id: done, reason: "schedule", status: "success" },
      { id: manual, reason: "manual", status: "in_progress" },
      { id: settings, reason: "settings", status: "in_progress" },
    ]);
  });

  it.each([
    { clock: "0:30 JST", now: "2026-03-10T15:30:00Z" },
    { clock: "5:59 JST", now: "2026-03-10T20:59:00Z" },
  ])(
    "returns 204 and makes no request at $clock when nothing is queued",
    async ({ now }) => {
      api.setTime(now);

      expect((await api.claim()).status).toBe(204);
      expect(await api.runs()).toEqual([]);
    },
  );

  it("returns 204 after 6:00 JST when today's daily run is done and nothing is queued", async () => {
    api.setTime("2026-03-11T03:00:00Z");
    const done = await api.addRun(
      "schedule",
      "2026-03-10T21:05:00Z",
      "success",
    );

    expect((await api.claim()).status).toBe(204);
    expect(await api.runs()).toEqual([
      { id: done, reason: "schedule", status: "success" },
    ]);
  });
});

describe("AC4: claim makes the daily run", () => {
  it.each([
    { clock: "6:00 JST", now: "2026-03-10T21:00:00Z" },
    // The UTC date is still the day before at 8:00 JST, and the same day at 10:00 JST.
    { clock: "8:00 JST", now: "2026-03-10T23:00:00Z" },
    { clock: "10:00 JST", now: "2026-03-11T01:00:00Z" },
    { clock: "23:30 JST", now: "2026-03-11T14:30:00Z" },
  ])("makes and hands over a schedule request at $clock", async ({ now }) => {
    api.setTime(now);

    const { reasons } = await api.claimRun();

    expect(reasons).toEqual(new Set(["schedule"]));
    expect(await api.runs()).toMatchObject([
      { reason: "schedule", status: "in_progress" },
    ]);
  });

  it.each<{ name: string; reason: Reason; requestedAt: string }>([
    {
      name: "yesterday morning's daily run",
      reason: "schedule",
      requestedAt: "2026-03-09T21:05:00Z",
    },
    {
      name: "a daily run of 23:50 JST yesterday",
      reason: "schedule",
      requestedAt: "2026-03-10T14:50:00Z",
    },
    {
      name: "a manual run after 6:00 JST today",
      reason: "manual",
      requestedAt: "2026-03-10T22:00:00Z",
    },
  ])(
    "does not count $name as today's daily run",
    async ({ reason, requestedAt }) => {
      api.setTime("2026-03-10T23:00:00Z");
      await api.addRun(reason, requestedAt, "success");

      expect((await api.claimRun()).reasons).toEqual(new Set(["schedule"]));
    },
  );

  it("makes one daily run a day, and the next one after 6:00 JST the next day", async () => {
    api.setTime("2026-03-10T21:05:00Z");
    const today = await api.claimRun();
    await api.finish(today.runId, "success");

    api.setTime("2026-03-11T09:00:00Z");
    expect((await api.claim()).status).toBe(204);
    api.setTime("2026-03-11T20:55:00Z");
    expect((await api.claim()).status).toBe(204);

    api.setTime("2026-03-11T21:05:00Z");
    const tomorrow = await api.claimRun();
    expect(tomorrow.reasons).toEqual(new Set(["schedule"]));
    expect(tomorrow.runId).not.toBe(today.runId);
  });
});

describe("AC5: claim while a run is in progress", () => {
  it("returns 204 and changes nothing within 30 minutes", async () => {
    const running = await api.addRun("manual");
    await api.claimRun();
    const waiting = await api.addRun("settings");
    api.advanceMinutes(29);

    expect((await api.claim()).status).toBe(204);
    expect(await api.statusOf(running)).toBe("in_progress");
    expect(await api.statusOf(waiting)).toBe("queued");
  });

  it("fails every request of the run and hands over the new one after 30 minutes", async () => {
    const lost = [await api.addRun("manual"), await api.addRun("settings")];
    const lostRun = await api.claimRun();
    const waiting = await api.addRun("manual");
    api.advanceMinutes(31);

    const next = await api.claimRun();

    expect(next.runId).not.toBe(lostRun.runId);
    expect(next.reasons).toEqual(new Set(["manual"]));
    for (const id of lost) {
      expect(await api.statusOf(id)).toBe("failure");
    }
    expect(await api.statusOf(waiting)).toBe("in_progress");
  });
});

describe("AC6: a request that arrives after claim", () => {
  it("stays queued during the run and is handed over by the claim after it finishes", async () => {
    const first = await api.addRun("manual");
    const firstRun = await api.claimRun();
    const late = await api.addRun("settings");

    expect(await api.statusOf(late)).toBe("queued");
    await api.finish(firstRun.runId, "success");
    expect(await api.statusOf(late)).toBe("queued");

    const nextRun = await api.claimRun();

    expect(nextRun.reasons).toEqual(new Set(["settings"]));
    expect(nextRun.runId).not.toBe(firstRun.runId);
    expect(await api.statusOf(late)).toBe("in_progress");
    expect(await api.statusOf(first)).toBe("success");
  });
});

describe("AC7: finish", () => {
  it.each<{ status: "success" | "failure"; again: "success" | "failure" }>([
    { status: "success", again: "failure" },
    { status: "failure", again: "success" },
  ])(
    "makes every request of the run $status, then returns 409 and keeps it",
    async ({ status, again }) => {
      const expected = [
        { id: await api.addRun("manual"), reason: "manual", status },
        { id: await api.addRun("settings"), reason: "settings", status },
      ];
      const { runId } = await api.claimRun();

      expect((await api.finish(runId, status)).status).toBe(204);
      expect(await api.runs()).toEqual(expected);

      expect((await api.finish(runId, again)).status).toBe(409);
      expect(await api.runs()).toEqual(expected);
    },
  );
});

describe("AC8: registered units are public", () => {
  it("serves each registered unit in the list and by itself", async () => {
    await api.addRun("manual");
    const { runId } = await api.claimRun();

    const { status } = await api.internal("PUT", "/results", {
      ...FIRST,
      runId,
    });

    expect(status).toBe(204);
    const names = FIRST.units.map(nameOf);
    const { analyzedAt, units } = await api.listUnits();
    expect([...units.keys()].toSorted()).toEqual(names.toSorted());
    expect(instant(analyzedAt)).toBe(instant(FIRST_ANALYZED_AT));
    await expectUnits(names, FIRST);
    await expectArticles(
      names.filter((name) => name.startsWith("article/")),
      FIRST,
    );
    const { body } = await api.getUnit("all/all");
    expect(instant(isObject(body) ? body.analyzedAt : undefined)).toBe(
      instant(FIRST_ANALYZED_AT),
    );
  });
});

describe("AC9: a second registration replaces the first", () => {
  it("serves only what the second one contains", async () => {
    await api.analyze(FIRST);
    await api.analyze(SECOND);

    const names = SECOND.units.map(nameOf);
    const { analyzedAt, units } = await api.listUnits();
    expect([...units.keys()].toSorted()).toEqual(names.toSorted());
    expect(instant(analyzedAt)).toBe(instant(SECOND_ANALYZED_AT));
    await expectUnits(names, SECOND);
    await expectGone([
      "article/qiita:q-old",
      "article/zenn:z-new-year",
      "article/zenn:z-spring",
      "source/zenn",
      "year/2023",
      "year/2024",
    ]);
  });
});

describe("AC10: a registration whose failedSources has zenn", () => {
  it("keeps the earlier Zenn articles and the units made only of them", async () => {
    await api.analyze(FIRST);
    await api.analyze({ ...SECOND, failedSources: ["zenn"] });

    const zennArticles = ["article/zenn:z-new-year", "article/zenn:z-spring"];
    const kept = ["source/zenn", "year/2024", ...zennArticles];
    await expectUnits(kept, FIRST);
    await expectArticles(zennArticles, FIRST);

    const replaced = SECOND.units.map(nameOf);
    await expectUnits(replaced, SECOND);
    await expectGone(["article/qiita:q-old", "year/2023"]);
    const { units } = await api.listUnits();
    expect([...units.keys()].toSorted()).toEqual(
      [...kept, ...replaced].toSorted(),
    );
  });
});

describe("AC11: a body that breaks the contract", () => {
  function manyWords(count: number): Word[] {
    return Array.from({ length: count }, (_, index) => [
      `語${String(index)}`,
      count - index,
    ]);
  }

  const allUnit = unit("all", "all", "全記事", 1, [["検証", 3]]);
  const newArticle = article("qiita", "q-next", "2025-07-01T00:00:00Z");
  const articleUnit = unit("article", "qiita:q-next", newArticle.title, 1, [
    ["検証", 3],
  ]);

  /** A body that is valid, and replaces all that FIRST registered, unless overridden. */
  function bodyOf(runId: number, overrides: JsonObject = {}): JsonObject {
    return {
      runId,
      analyzedAt: SECOND_ANALYZED_AT,
      failedSources: [],
      articles: [newArticle],
      units: [allUnit, articleUnit],
      ...overrides,
    };
  }

  function without(value: JsonObject, key: string): JsonObject {
    return Object.fromEntries(
      Object.entries(value).filter(([name]) => name !== key),
    );
  }

  async function startSecondRun(): Promise<number> {
    await api.analyze(FIRST);
    await api.addRun("manual");
    return (await api.claimRun()).runId;
  }

  const broken: { name: string; body: (runId: number) => string }[] = [
    {
      name: "301 words in a unit",
      body: (runId) =>
        JSON.stringify(
          bodyOf(runId, {
            units: [
              unit("all", "all", "全記事", 1, manyWords(301)),
              articleUnit,
            ],
          }),
        ),
    },
    ...["runId", "analyzedAt", "failedSources", "articles", "units"].map(
      (key) => ({
        name: `no ${key}`,
        body: (runId: number) => JSON.stringify(without(bodyOf(runId), key)),
      }),
    ),
    ...["source", "sourceId", "title", "url", "publishedAt"].map((key) => ({
      name: `an article without ${key}`,
      body: (runId: number) =>
        JSON.stringify(bodyOf(runId, { articles: [without(newArticle, key)] })),
    })),
    ...["type", "key", "label", "stats", "words"].map((key) => ({
      name: `a unit without ${key}`,
      body: (runId: number) =>
        JSON.stringify(
          bodyOf(runId, { units: [without(allUnit, key), articleUnit] }),
        ),
    })),
    ...["articleCount", "totalTokens", "distinctTokens"].map((key) => ({
      name: `a unit whose stats have no ${key}`,
      body: (runId: number) =>
        JSON.stringify(
          bodyOf(runId, {
            units: [
              { ...allUnit, stats: without(allUnit.stats, key) },
              articleUnit,
            ],
          }),
        ),
    })),
    {
      name: "a frequency that is not a number",
      body: (runId) =>
        JSON.stringify(
          bodyOf(runId, {
            units: [{ ...allUnit, words: [["検証", "three"]] }, articleUnit],
          }),
        ),
    },
    {
      name: "text that is not JSON",
      body: (runId) => JSON.stringify(bodyOf(runId)).slice(0, -1),
    },
  ];

  it.each(broken)(
    "returns 400 and keeps the earlier results for $name",
    async ({ body }) => {
      const runId = await startSecondRun();
      const before = await api.snapshot();

      const { status } = await api.send("PUT", "/api/internal/results", {
        authorization: `Bearer ${await api.token()}`,
        body: body(runId),
      });

      expect(status).toBe(400);
      expect(await api.snapshot()).toEqual(before);
    },
  );

  it("control: accepts the same body unbroken, with exactly 300 words in a unit", async () => {
    const words = manyWords(300);
    const runId = await startSecondRun();

    const { status } = await api.internal(
      "PUT",
      "/results",
      bodyOf(runId, {
        units: [unit("all", "all", "全記事", 1, words), articleUnit],
      }),
    );

    expect(status).toBe(204);
    expect((await api.getUnit("all/all")).body).toMatchObject({ words });
    await expectGone(["source/qiita", "article/qiita:q-old"]);
  });
});

describe("AC12: before any analysis", () => {
  it("serves an empty list with a null analyzedAt, and 404 for the unit of all articles", async () => {
    const list = await api.send("GET", "/api/public/units");

    expect(list.status).toBe(200);
    expect(list.body).toEqual({ units: [], analyzedAt: null });
    expect((await api.getUnit("all/all")).status).toBe(404);
  });
});

describe("AC13: the order of a unit's words", () => {
  it("is by descending frequency, then by code point", async () => {
    // U+20BB7 sorts before U+FA11 and U+FF21 by UTF-16 code unit, but after them by code point.
    const ordered: Word[] = [
      ["頻出", 100],
      ["中位", 20],
      ["B", 9],
      ["a", 9],
      ["あ", 9],
      ["ア", 9],
      ["語", 9],
      ["語彙", 9],
      ["\u{FA11}", 9],
      ["\u{FF21}", 9],
      ["\u{20BB7}", 9],
      ["稀少", 1],
    ];
    const order = [10, 3, 11, 7, 0, 9, 5, 2, 8, 1, 6, 4];
    const shuffled = order.flatMap((index) => ordered.slice(index, index + 1));

    await api.analyze({
      analyzedAt: FIRST_ANALYZED_AT,
      failedSources: [],
      articles: [article("qiita", "q-words", "2025-04-01T00:00:00Z")],
      units: [
        unit("all", "all", "全記事", 1, shuffled),
        unit("article", "qiita:q-words", "架空の記事 q-words", 1, shuffled),
      ],
    });

    for (const name of ["all/all", "article/qiita:q-words"]) {
      const { body } = await api.getUnit(name);
      expect(isObject(body) ? body.words : undefined, name).toEqual(ordered);
    }
  });
});
