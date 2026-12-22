import { describe, expect, test } from "vitest";
import { cloudDescription } from "../src/cloud-description";
import { formatJapanShortTime, formatJapanTime } from "../src/japan-time";
import { pngName } from "../src/png-name";
import { titleMatches } from "../src/title-match";
import type { Word } from "../src/units";

describe("titleMatches", () => {
  test.each([
    ["データ移行の手順書", "移行の手"],
    ["Reactの状態管理入門", "react"],
    ["TypeScriptの型", "TYPESCRIPT"],
    ["ＲＥＡＣＴで描く地図", "Ｒｅａｃｔ"],
    ["ＲＥＡＣＴで描く地図", "react"],
    ["架空の開発日記２０２５", "2025"],
    ["データ移行の手順書", "ﾃﾞｰﾀ"],
    ["ﾃｽﾄ自動化の覚え書き", "テスト"],
    ["どの題名も", ""],
  ])("finds %j by %j", (title, query) => {
    expect(titleMatches(title, query)).toBe(true);
  });

  test("folds the case only, without spelling letters out", () => {
    expect(titleMatches("Straße", "SS")).toBe(false);
  });

  test("leaves out a title without the text", () => {
    expect(titleMatches("データ移行の手順書", "存在しない")).toBe(false);
  });
});

describe("formatJapanTime", () => {
  test.each([
    ["2026-12-16T21:03:12Z", "2026/12/17 06:03"],
    ["2026-01-31T15:04:59Z", "2026/02/01 00:04"],
    ["2025-12-31T23:59:00.000Z", "2026/01/01 08:59"],
  ])("writes %s as %s", (time, written) => {
    expect(formatJapanTime(time)).toBe(written);
  });
});

describe("formatJapanShortTime", () => {
  test.each([
    ["2026-12-16T21:03:12Z", "12/17 06:03"],
    ["2025-12-31T15:00:00.000Z", "01/01 00:00"],
  ])("writes %s as %s", (time, written) => {
    expect(formatJapanShortTime(time)).toBe(written);
  });
});

describe("pngName", () => {
  test("names the file after the unit and the word count", () => {
    expect(pngName({ type: "year", key: "2025" }, 50)).toBe(
      "wordcloud-year-2025-50.png",
    );
  });

  test("replaces every colon, which file systems refuse", () => {
    expect(pngName({ type: "article", key: "zenn:a:b" }, 20)).toBe(
      "wordcloud-article-zenn-a-b-20.png",
    );
  });
});

describe("cloudDescription", () => {
  const words: Word[] = [
    ["設計", 9],
    ["試験", 8],
    ["配信", 7],
    ["記録", 6],
    ["検索", 5],
    ["通知", 4],
  ];

  test("names the unit and its five most frequent words", () => {
    const description = cloudDescription("全記事", words);

    expect(description).toMatch(/全記事.*設計.*試験.*配信.*記録.*検索/);
    expect(description).not.toContain("通知");
  });

  test("names only the unit when it has no word", () => {
    expect(cloudDescription("コードだけの記事", [])).toBe("コードだけの記事");
  });
});
