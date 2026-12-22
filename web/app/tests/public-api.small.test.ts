import { describe, expect, test } from "vitest";
import { createPublicApi } from "../src/public-api";

const listing = {
  analyzedAt: "2026-12-17T21:03:12Z",
  units: [
    { type: "all", key: "all", label: "全記事", articleCount: 2 },
    { type: "article", key: "zenn:a", label: "記事", articleCount: 1 },
  ],
};

const unit = {
  type: "article",
  key: "zenn:a",
  label: "記事",
  stats: { articleCount: 1, totalTokens: 10, distinctTokens: 8 },
  analyzedAt: "2026-12-17T21:03:12Z",
  words: [["語", 3]],
};

const answering = (response: () => Response) => {
  const requests: { url: string; signal: AbortSignal | null | undefined }[] =
    [];
  const api = createPublicApi((url, init) => {
    requests.push({ url, signal: init.signal });
    return Promise.resolve(response());
  });
  return { api, requests };
};

const json = (body: unknown) => () => Response.json(body);
const signal = new AbortController().signal;

describe("fetchUnits", () => {
  test("reads the list of units", async () => {
    const { api, requests } = answering(json(listing));

    await expect(api.fetchUnits(signal, false)).resolves.toStrictEqual({
      analyzedAt: "2026-12-17T21:03:12Z",
      units: [
        { type: "all", key: "all", label: "全記事" },
        { type: "article", key: "zenn:a", label: "記事" },
      ],
    });
    expect(requests).toStrictEqual([{ url: "/api/public/units", signal }]);
  });

  test.each([
    [false, "default"],
    [true, "no-cache"],
  ])("reads the list again: %s, with the cache %s", async (again, cache) => {
    const caches: (string | undefined)[] = [];
    const api = createPublicApi((_url, init) => {
      caches.push(init.cache);
      return Promise.resolve(Response.json(listing));
    });

    await api.fetchUnits(signal, again);

    expect(caches).toStrictEqual([cache]);
  });

  test("reads the list from before the first analysis", async () => {
    const { api } = answering(json({ analyzedAt: null, units: [] }));

    await expect(api.fetchUnits(signal, false)).resolves.toStrictEqual({
      analyzedAt: null,
      units: [],
    });
  });

  test.each([
    null,
    "text",
    { units: [] },
    { analyzedAt: 1, units: [] },
    { analyzedAt: "yesterday", units: [] },
    { analyzedAt: null, units: {} },
    { analyzedAt: null, units: [null] },
    { analyzedAt: null, units: [{ type: "other", key: "a", label: "a" }] },
    { analyzedAt: null, units: [{ type: "all", key: 1, label: "a" }] },
    { analyzedAt: null, units: [{ type: "all", key: "all" }] },
  ])("fails on a list of another shape: %j", async (body) => {
    const { api } = answering(json(body));

    await expect(api.fetchUnits(signal, false)).rejects.toThrow("unexpected");
  });

  // A wrong setting of the hosting would answer the path of the API with the page.
  test("fails on a 200 that is not JSON", async () => {
    const { api } = answering(() => new Response("<!doctype html>"));

    await expect(api.fetchUnits(signal, false)).rejects.toThrow(SyntaxError);
  });

  test("fails on a status other than 200, even with a list in the body", async () => {
    const { api } = answering(() => Response.json(listing, { status: 500 }));

    await expect(api.fetchUnits(signal, false)).rejects.toThrow("500");
  });
});

describe("fetchUnit", () => {
  test("reads a unit, with its key encoded in the path", async () => {
    const { api, requests } = answering(json(unit));

    await expect(
      api.fetchUnit({ type: "article", key: "zenn:a" }, signal),
    ).resolves.toStrictEqual({
      type: "article",
      key: "zenn:a",
      label: "記事",
      stats: unit.stats,
      words: [["語", 3]],
    });
    expect(requests).toStrictEqual([
      { url: "/api/public/units/article/zenn%3Aa", signal },
    ]);
  });

  test.each([
    "a unit",
    { ...unit, label: 1 },
    { ...unit, stats: null },
    { ...unit, stats: { ...unit.stats, articleCount: "1" } },
    { ...unit, stats: { ...unit.stats, totalTokens: null } },
    { ...unit, stats: { articleCount: 1, totalTokens: 1 } },
    { ...unit, words: "語" },
    { ...unit, words: ["語"] },
    { ...unit, words: [["語"]] },
    { ...unit, words: [[3, 3]] },
    { ...unit, words: [["語", "3"]] },
    { ...unit, words: [["語", 3, 1]] },
    {
      ...unit,
      words: [["語", 3], ["語"]],
    },
    [],
  ])("fails on a unit of another shape: %j", async (body) => {
    const { api } = answering(json(body));

    await expect(
      api.fetchUnit({ type: "article", key: "zenn:a" }, signal),
    ).rejects.toThrow("unexpected");
  });
});
