import { describe, expect, test } from "vitest";
import { fontSizes } from "../src/font-sizes";

describe("fontSizes", () => {
  test("draws the most frequent word at 120px and the least at 14px", () => {
    const [largest, , smallest] = fontSizes([50, 30, 10]);

    expect(largest).toBe(120);
    expect(smallest).toBe(14);
  });

  test("follows the square root of the frequency between them", () => {
    // 35 is a quarter of the way from 10 to 110, whose square root is a half.
    expect(fontSizes([110, 35, 10])[1]).toBe(67);
  });

  test("draws a lone word at 120px", () => {
    expect(fontSizes([3])).toStrictEqual([120]);
  });

  test.each([
    [300, Math.sqrt((1280 * 720) / (8 * 300))],
    [20, Math.sqrt(5760)],
    [2, 120],
    [1000, 14],
  ])("draws %i words of one frequency at %d px each", (count, size) => {
    const sizes = fontSizes(Array.from({ length: count }, () => 4));

    expect(sizes).toStrictEqual(Array.from({ length: count }, () => size));
  });

  test("gives nothing for no word", () => {
    expect(fontSizes([])).toStrictEqual([]);
  });
});
