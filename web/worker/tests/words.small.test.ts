import { describe, expect, it } from "vitest";
import { sortWords } from "../src/words";
import type { Word } from "../src/words";

describe("sortWords", () => {
  it("puts the more frequent word first", () => {
    const words: Word[] = [
      ["稀", 1],
      ["頻", 5],
      ["中", 3],
    ];

    expect(sortWords(words)).toEqual([
      ["頻", 5],
      ["中", 3],
      ["稀", 1],
    ]);
  });

  it("orders words of the same frequency by code point", () => {
    // U+20BB7 is a surrogate pair, which sorts before U+FA11 by UTF-16 code unit
    // but after it by code point.
    const words: Word[] = [
      ["\u{20BB7}", 2],
      ["\u{FF21}", 2],
      ["語彙", 2],
      ["語", 2],
      ["\u{FA11}", 2],
      ["a", 2],
      ["B", 2],
    ];

    expect(sortWords(words).map(([word]) => word)).toEqual([
      "B",
      "a",
      "語",
      "語彙",
      "\u{FA11}",
      "\u{FF21}",
      "\u{20BB7}",
    ]);
  });

  it("orders words that share a prefix, also when the prefix holds a surrogate pair", () => {
    const words: Word[] = [
      ["\u{20BB7}b", 1],
      ["\u{20BB7}", 1],
      ["\u{20BB7}a", 1],
      ["\u{FA11}\u{20BB7}", 1],
    ];

    expect(sortWords(words).map(([word]) => word)).toEqual([
      "\u{FA11}\u{20BB7}",
      "\u{20BB7}",
      "\u{20BB7}a",
      "\u{20BB7}b",
    ]);
  });

  it("does not change the list it is given", () => {
    const words: Word[] = [
      ["b", 1],
      ["a", 2],
    ];

    sortWords(words);

    expect(words).toEqual([
      ["b", 1],
      ["a", 2],
    ]);
  });
});
