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
      list: [
        ["設計", 120, 0],
        // Chromium caches a font by its size to a hundredth of a px, so a fraction would
        // be drawn at whichever size close to it came first (from 88.95 here).
        ["試験", 89, 1],
        ["配信", 14, 2],
      ],
      shrinkToFit: true,
      rotateRatio: 0,
      shuffle: false,
      backgroundColor: "#0b1020",
      fontWeight: "700",
      fontFamily: '"Noto Sans JP"',
    });
    expect(options?.color("配信", 14, 14, 0, 0, [2])).toBe("rgb(255, 0, 255)");
    expect(options?.color("設計", 120, 120, 0, 0, [0])).toBe(
      "rgb(0, 255, 255)",
    );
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
