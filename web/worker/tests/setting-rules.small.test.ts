import { describe, expect, it } from "vitest";
import {
  isAccount,
  isPathStep,
  isReading,
  isTerm,
  normalizeText,
  PARTS_OF_SPEECH,
} from "../src/setting-rules";

describe("normalizeText", () => {
  it.each([
    { typed: " こと　", kept: "こと" },
    { typed: "ＡＢＣ", kept: "ABC" },
    { typed: "ﾃﾞｰﾀ", kept: "データ" },
    { typed: "a b", kept: "a b" },
    { typed: "Abc", kept: "Abc" },
  ])("keeps $typed as $kept", ({ typed, kept }) => {
    expect(normalizeText(typed)).toBe(kept);
  });

  it("trims also the spaces that only the normalization brings out", () => {
    // U+00A8 becomes a space followed by a combining mark.
    expect(normalizeText("\u00A8")).toBe("\u0308");
  });
});

describe("isAccount", () => {
  it.each(["", "a", "kakuu-user_1", "k".repeat(40)])("takes %j", (text) => {
    expect(isAccount(text)).toBe(true);
  });

  it.each(["k".repeat(41), "a b", "a/b", "架空", "a.b", "a\n", "@a"])(
    "refuses %j",
    (text) => {
      expect(isAccount(text)).toBe(false);
    },
  );
});

describe("isTerm", () => {
  it.each(["こ", "a b", "C#", "あ".repeat(50), "𠮷".repeat(50)])(
    "takes %j",
    (text) => {
      expect(isTerm(text)).toBe(true);
    },
  );

  it.each([
    { name: "nothing", text: "" },
    { name: "51 characters", text: "あ".repeat(51) },
    { name: "a line break", text: "あ\nい" },
    { name: "a null character", text: "あ\0" },
    { name: "a lone surrogate", text: "あ\uD842" },
  ])("refuses $name", ({ text }) => {
    expect(isTerm(text)).toBe(false);
  });
});

describe("isPathStep", () => {
  it.each([".", ".."])("is true for %j", (text) => {
    expect(isPathStep(text)).toBe(true);
  });

  it.each(["...", "a.", ".a", ""])("is false for %j", (text) => {
    expect(isPathStep(text)).toBe(false);
  });
});

describe("isReading", () => {
  it.each(["ァ", "ヺ", "ヴァイオリン", "ヶ", "データー", "ア".repeat(100)])(
    "takes %j",
    (text) => {
      expect(isReading(text)).toBe(true);
    },
  );

  it.each([
    "",
    "ア".repeat(101),
    "かな",
    "架空",
    "ア イ",
    "ア・イ",
    "ｱ",
    "A",
    "アa",
  ])("refuses %j", (text) => {
    expect(isReading(text)).toBe(false);
  });
});

describe("PARTS_OF_SPEECH", () => {
  it("has the 16 parts of speech of docs/api-design.md in their order", () => {
    expect(PARTS_OF_SPEECH.join("、")).toBe(
      "名詞、代名詞、形状詞、連体詞、副詞、接続詞、感動詞、動詞、形容詞、助動詞、助詞、接頭辞、接尾辞、記号、補助記号、空白",
    );
  });
});
