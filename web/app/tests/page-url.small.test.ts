import { describe, expect, test } from "vitest";
import { pageSearch, readPageUrl } from "../src/page-url";

describe("readPageUrl", () => {
  test("reads the unit and the word count", () => {
    expect(
      readPageUrl("?type=article&key=zenn%3Aa-note&limit=30"),
    ).toStrictEqual({
      unit: { type: "article", key: "zenn:a-note" },
      wordCount: 30,
    });
  });

  test.each([
    "",
    "?type=unknown&key=qiita",
    "?type=source",
    "?key=qiita",
    "?type=source&key=",
  ])("asks for all articles for %j", (search) => {
    expect(readPageUrl(search).unit).toStrictEqual({ type: "all", key: "all" });
  });

  test.each([
    "",
    "?limit=",
    "?limit=0",
    "?limit=301",
    "?limit=-1",
    "?limit=1.5",
    "?limit=1e2",
    "?limit=abc",
  ])("uses 100 words for %j", (search) => {
    expect(readPageUrl(search).wordCount).toBe(100);
  });
});

describe("pageSearch", () => {
  test("writes a query that reads back as the same unit and count", () => {
    const view = {
      unit: { type: "article", key: "qiita:a b&c" },
      wordCount: 7,
    } as const;

    const search = pageSearch(view);

    expect(search.startsWith("?type=article&key=")).toBe(true);
    expect(readPageUrl(search)).toStrictEqual(view);
  });
});
