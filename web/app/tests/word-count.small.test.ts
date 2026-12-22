import { describe, expect, test } from "vitest";
import { parseWordCount } from "../src/word-count";

describe("parseWordCount", () => {
  test.each([
    ["1", 1],
    ["300", 300],
    ["100", 100],
    [" 25 ", 25],
    ["　１２　", 12],
    ["４８", 48],
    ["0012", 12],
  ])("reads %j as %i words", (text, count) => {
    expect(parseWordCount(text)).toBe(count);
  });

  test.each([
    "",
    "   ",
    "0",
    "301",
    "３０１",
    "1000",
    "1.5",
    "1e2",
    "-1",
    "+5",
    "1 0",
    "abc",
    "①",
    "25語",
    "a25",
  ])("rejects %j", (text) => {
    expect(parseWordCount(text)).toBeUndefined();
  });
});
