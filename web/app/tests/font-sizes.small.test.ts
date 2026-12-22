import { describe, expect, test } from "vitest";
import { fontSizes } from "../src/font-sizes";

// The range of docs/design.md 5, in px.
const SMALLEST = 14;
const LARGEST = 120;

const same = (count: number) => Array.from({ length: count }, () => 4);
const sizeOfEach = (count: number) => {
  const [size = Number.NaN, ...rest] = fontSizes(same(count));
  expect(rest.every((other) => other === size)).toBe(true);
  return size;
};

describe("fontSizes", () => {
  test("draws a more frequent word larger", () => {
    const sizes = fontSizes([110, 80, 35, 11, 10]);

    expect(sizes).toStrictEqual(sizes.toSorted((a, b) => b - a));
    expect(new Set(sizes).size).toBe(5);
  });

  test("draws words of one frequency at one size", () => {
    const [first, second, third, fourth] = fontSizes([50, 20, 20, 3]);

    expect(second).toBe(third);
    expect(first).not.toBe(second);
    expect(third).not.toBe(fourth);
  });

  test("shrinks words of one frequency as they grow in number", () => {
    const sizes = [20, 100, 300].map(sizeOfEach);

    expect(sizes).toStrictEqual(sizes.toSorted((a, b) => b - a));
    expect(new Set(sizes).size).toBe(3);
  });

  test.each([
    [[1000, 999, 1]],
    [[5000, 1]],
    [[2, 1]],
    [same(1)],
    [same(2)],
    [same(1000)],
  ])("keeps every size within the range", (frequencies) => {
    const sizes = fontSizes(frequencies);

    expect(sizes).toHaveLength(frequencies.length);
    for (const size of sizes) {
      expect(size).toBeGreaterThanOrEqual(SMALLEST);
      expect(size).toBeLessThanOrEqual(LARGEST);
    }
  });

  test("gives nothing for no word", () => {
    expect(fontSizes([])).toStrictEqual([]);
  });
});
