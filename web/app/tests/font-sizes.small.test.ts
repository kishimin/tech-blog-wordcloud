import { describe, expect, test } from "vitest";
import { CANVAS_HEIGHT, CANVAS_WIDTH } from "../src/canvas-size";
import { fontSizes } from "../src/font-sizes";
import type { Word } from "../src/units";

/** `count` words of `length` full-width letters each, which are as wide as they are high. */
const words = (
  frequency: number,
  count: number,
  { length = 3, letter = "語" }: { length?: number; letter?: string } = {},
): Word[] =>
  Array.from({ length: count }, (): Word => [letter.repeat(length), frequency]);

const largest = (list: readonly Word[]) => Math.max(...fontSizes(list));
const smallest = (list: readonly Word[]) => Math.min(...fontSizes(list));

/** The share of the image that the words take, each with the margin of docs/design.md 5. */
const share = (list: readonly Word[], sizes: readonly number[]) =>
  sizes.reduce((sum, size, rank) => {
    const letters = list[rank]?.[0].length ?? 0;
    return sum + (size * letters + 8) * (size + 8);
  }, 0) /
  (CANVAS_WIDTH * CANVAS_HEIGHT);

const CROWDED: { name: string; list: Word[] }[] = [
  {
    name: "a short article",
    list: [...words(3, 5), ...words(2, 30), ...words(1, 265)],
  },
  { name: "two frequencies", list: [...words(2, 100), ...words(1, 200)] },
  { name: "one frequency", list: words(4, 300) },
  {
    name: "long words",
    list: [...words(2, 100, { length: 12 }), ...words(1, 200, { length: 12 })],
  },
];

describe("fontSizes", () => {
  test("draws a more frequent word larger", () => {
    const sizes = fontSizes(
      [110, 80, 35, 11, 10].flatMap((frequency) => words(frequency, 1)),
    );

    expect(sizes).toStrictEqual(sizes.toSorted((a, b) => b - a));
    expect(new Set(sizes).size).toBe(5);
  });

  test("draws words of one frequency at one size", () => {
    const [first, second, third, fourth] = fontSizes([
      ["設計", 50],
      ["試験", 20],
      ["配信の記録", 20],
      ["図", 3],
    ]);

    expect(second).toBe(third);
    expect(first).not.toBe(second);
    expect(third).not.toBe(fourth);
  });

  test.each([[[1000, 999, 1]], [[5000, 1]]])(
    "uses the same range whatever the frequencies are, while there is room",
    (frequencies) => {
      const sizes = fontSizes(
        frequencies.flatMap((frequency) => words(frequency, 1)),
      );

      expect([sizes.at(0), sizes.at(-1)]).toStrictEqual(
        fontSizes([...words(2, 1), ...words(1, 1)]),
      );
    },
  );

  test("draws a single word as large as the largest of several", () => {
    expect(fontSizes(words(7, 1))).toStrictEqual([
      largest([...words(2, 1), ...words(1, 1)]),
    ]);
  });

  test.each(CROWDED)(
    "makes the words of $name fit, and no smaller than needed",
    ({ list }) => {
      const sizes = fontSizes(list);

      expect(share(list, sizes)).toBeLessThanOrEqual(0.7);
      // Two pixels more, because lowering the largest size by one may round to no change.
      expect(
        share(
          list,
          sizes.map((size) => size + 2),
        ),
      ).toBeGreaterThan(0.7);
    },
  );

  test.each(CROWDED.filter(({ name }) => name !== "one frequency"))(
    "keeps the frequencies of $name apart",
    ({ list }) => {
      const sizes = fontSizes(list);

      expect(new Set(sizes).size).toBe(
        new Set(list.map(([, frequency]) => frequency)).size,
      );
      expect(sizes).toStrictEqual(sizes.toSorted((a, b) => b - a));
    },
  );

  test("lowers the large words before the small ones", () => {
    const roomy = [...words(2, 1), ...words(1, 1)];
    const crowded = [...words(2, 60), ...words(1, 60)];

    expect(largest(crowded)).toBeLessThan(largest(roomy));
    expect(smallest(crowded)).toBe(smallest(roomy));
  });

  test("gives narrow letters less room than wide ones", () => {
    expect(largest(words(1, 300, { letter: "a" }))).toBeGreaterThan(
      largest(words(1, 300, { letter: "語" })),
    );
    // The last narrow letter, and the first wide one.
    expect(largest(words(1, 300, { letter: "\u00ff" }))).toBe(
      largest(words(1, 300, { letter: "a" })),
    );
    expect(largest(words(1, 300, { letter: "\u0100" }))).toBe(
      largest(words(1, 300, { letter: "語" })),
    );
  });

  test("gives whole pixels", () => {
    const list = [9, 7, 4, 2, 1].flatMap((frequency) => words(frequency, 20));

    expect(fontSizes(list).every((size) => Number.isInteger(size))).toBe(true);
  });

  test("ends with a size for words that cannot fit", () => {
    const sizes = fontSizes(words(1, 300, { length: 1000 }));

    expect(sizes).toHaveLength(300);
    expect(sizes.every((size) => size > 0)).toBe(true);
  });

  test("gives nothing for no word", () => {
    expect(fontSizes([])).toStrictEqual([]);
  });
});
