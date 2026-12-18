import { describe, expect, test } from "vitest";
import { wordColor } from "../src/word-color";

describe("wordColor", () => {
  test("paints the most frequent word cyan", () => {
    expect(wordColor(0, 3)).toBe("rgb(0, 255, 255)");
  });

  test("paints the least frequent word magenta", () => {
    expect(wordColor(2, 3)).toBe("rgb(255, 0, 255)");
  });

  test("blends the colors of the words in between", () => {
    expect(wordColor(1, 3)).toBe("rgb(127.5, 127.5, 255)");
  });

  test("paints a lone word cyan instead of dividing by zero", () => {
    expect(wordColor(0, 1)).toBe("rgb(0, 255, 255)");
  });
});
