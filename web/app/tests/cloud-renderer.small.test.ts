// @vitest-environment happy-dom
import { describe, expect, test, vi } from "vitest";
import { createRenderCloud } from "../src/cloud-renderer";
import type { WordCloudOptions } from "wordcloud";
import type { Word } from "../src/units";

const words: Word[] = [
  ["設計", 30],
  ["試験", 20],
  ["配信", 10],
];

const drawing = (loadFont = () => Promise.resolve()) => {
  const drawn: { canvas: HTMLElement; options: WordCloudOptions }[] = [];
  const stop = vi.fn();
  const wordCloud = Object.assign(
    (canvas: HTMLElement, options: WordCloudOptions) => {
      drawn.push({ canvas, options });
    },
    { stop },
  );
  const fonts: { font: string; text: string }[] = [];
  const render = createRenderCloud({
    wordCloud,
    loadFont: (font, text) => {
      fonts.push({ font, text });
      return loadFont();
    },
  });
  return {
    render,
    drawn,
    stop,
    fonts,
    canvas: document.createElement("canvas"),
  };
};

const ignore = (): void => undefined;
const settled = () => new Promise((resolve) => setImmediate(resolve));
const finish = (canvas: HTMLElement) =>
  canvas.dispatchEvent(new CustomEvent("wordcloudstop"));

describe("createRenderCloud", () => {
  test("draws only after the font of the words is read", async () => {
    let read = (): void => undefined;
    const { render, drawn, fonts, canvas } = drawing(
      () => new Promise<void>((resolve) => (read = resolve)),
    );

    render(canvas, words, () => undefined, ignore);
    await settled();

    expect(drawn).toStrictEqual([]);
    expect(fonts).toHaveLength(1);
    expect(fonts[0]?.font).toBe('700 120px "Noto Sans JP"');
    // The library measures these two letters to size the box of every word.
    expect(fonts[0]?.text).toBe("設計試験配信mＷ");

    read();
    await settled();

    expect(drawn).toHaveLength(1);
    expect(drawn[0]?.canvas).toBe(canvas);
  });

  test("places the words the same way every time, by size and rank", async () => {
    const { render, drawn, canvas } = drawing();

    render(canvas, words, () => undefined, ignore);
    await settled();

    const options = drawn[0]?.options;
    expect(options).toMatchObject({
      shrinkToFit: true,
      rotateRatio: 0,
      shuffle: false,
      fontWeight: "700",
      fontFamily: '"Noto Sans JP"',
    });
    expect(options?.list.map(([word, , rank]) => [word, rank])).toStrictEqual([
      ["設計", 0],
      ["試験", 1],
      ["配信", 2],
    ]);
    const sizes = options?.list.map(([, size]) => size) ?? [];
    expect(sizes).toStrictEqual(sizes.toSorted((a, b) => b - a));
    expect(new Set(sizes).size).toBe(words.length);
    // Chromium reuses a font of a close size, so a fraction would be drawn with whichever
    // was used before.
    expect(sizes.every((size) => Number.isInteger(size))).toBe(true);
  });

  test("keeps whole sizes while a word is shrunk to fit", async () => {
    const { render, drawn, canvas } = drawing();

    render(canvas, words, () => undefined, ignore);
    await settled();

    // The library asks this for the size to draw, each time after it has shrunk the word.
    const sizeOf = drawn[0]?.options.weightFactor;
    const [first = 0, second = 0] = [90, 67.5].map((size) => sizeOf?.(size));
    expect(first).toBe(90);
    expect(Number.isInteger(second)).toBe(true);
    expect(Math.abs(second - 67.5)).toBeLessThan(1);
    // A size of 0 would leave the word out without a sign.
    expect(sizeOf?.(1)).toBe(1);
    expect(sizeOf?.(0.4)).toBeGreaterThan(0);
  });

  test("colors each word by its rank", async () => {
    const { render, drawn, canvas } = drawing();

    render(canvas, words, () => undefined, ignore);
    await settled();

    const color = drawn[0]?.options.color;
    const colors = words.map(([word], rank) =>
      color?.(word, 1, 1, 0, 0, [rank]),
    );
    expect(new Set(colors).size).toBe(words.length);
  });

  test("tells that it has finished when the library says so", async () => {
    const { render, canvas } = drawing();
    const onDrawn = vi.fn();

    render(canvas, words, onDrawn, ignore);
    await settled();
    expect(onDrawn).not.toHaveBeenCalled();
    finish(canvas);
    finish(canvas);

    expect(onDrawn).toHaveBeenCalledTimes(1);
  });

  test("draws nothing and tells it when the font cannot be read", async () => {
    const { render, drawn, canvas } = drawing(() =>
      Promise.reject(new Error("no font")),
    );
    const onDrawn = vi.fn();
    const onFailed = vi.fn();

    render(canvas, words, onDrawn, onFailed);
    await settled();

    // Another font would give a picture that differs from reader to reader.
    expect(drawn).toStrictEqual([]);
    expect(onFailed).toHaveBeenCalledTimes(1);
    expect(onDrawn).not.toHaveBeenCalled();
  });

  test("ignores a failure that arrives after the drawing was cancelled", async () => {
    let fail = (): void => undefined;
    const { render, canvas } = drawing(
      () =>
        new Promise<void>((_resolve, reject) => {
          fail = () => {
            reject(new Error("no font"));
          };
        }),
    );
    const onFailed = vi.fn();

    const cancel = render(canvas, words, () => undefined, onFailed);
    cancel();
    fail();
    await settled();

    expect(onFailed).not.toHaveBeenCalled();
  });

  test("draws a unit without a word, so that it can finish", async () => {
    const { render, drawn, canvas } = drawing();

    render(canvas, [], () => undefined, ignore);
    await settled();

    expect(drawn[0]?.options.list).toStrictEqual([]);
  });

  test("never starts a drawing cancelled while the font was read", async () => {
    const { render, drawn, stop, canvas } = drawing();

    render(canvas, words, () => undefined, ignore)();
    await settled();

    expect(drawn).toStrictEqual([]);
    expect(stop).not.toHaveBeenCalled();
  });

  test("stops a cancelled drawing and ignores its end", async () => {
    const { render, stop, canvas } = drawing();
    const onDrawn = vi.fn();

    const cancel = render(canvas, words, onDrawn, ignore);
    await settled();
    cancel();
    finish(canvas);

    expect(stop).toHaveBeenCalledTimes(1);
    expect(onDrawn).not.toHaveBeenCalled();
  });
});
