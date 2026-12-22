import type { WordCloud, WordCloudOptions } from "wordcloud";
import { fontSizes } from "./font-sizes";
import type { Word } from "./units";
import { wordColor } from "./word-color";

/**
 * Draws the words, calls `onDrawn` once at the end, and returns how to cancel. Calls
 * `onFailed` instead when the font cannot be read, unless cancelled before.
 */
export type RenderCloud = (
  canvas: HTMLCanvasElement,
  words: readonly Word[],
  onDrawn: () => void,
  onFailed: () => void,
) => () => void;

export interface CloudLibraries {
  readonly wordCloud: WordCloud;
  /** Reads the faces of a CSS font that the text needs. */
  readonly loadFont: (font: string, text: string) => Promise<unknown>;
}

const FONT_FAMILY = '"Noto Sans JP"';
const FONT_WEIGHT = "700";
const BACKGROUND = "#0b1020";
// The font is split by ranges of characters, so the size asked for does not matter.
const FONT_TO_READ = `${FONT_WEIGHT} 120px ${FONT_FAMILY}`;
// The library measures these to size the box of every word. Without their faces, the
// layout would depend on what was read before.
const MEASURED_LETTERS = "mＷ";

/**
 * Whole, because Chromium reuses a font of a close size: a fraction would be drawn with
 * whichever was used before, and the same words would not always give the same image. Not
 * below 1px, where rounding would give 0 and the library would leave the word out.
 */
const wholeSize = (size: number): number =>
  size < 1 ? size : Math.round(size);

const options = (words: readonly Word[]): WordCloudOptions => {
  const sizes = fontSizes(words);
  return {
    // A new list each time, because shrinking to fit rewrites it.
    list: words.map(([word], rank) => [word, Number(sizes[rank]), rank]),
    color: (_word, _weight, _size, _distance, _theta, [rank]) =>
      wordColor(rank, words.length),
    backgroundColor: BACKGROUND,
    fontFamily: FONT_FAMILY,
    fontWeight: FONT_WEIGHT,
    rotateRatio: 0,
    shuffle: false,
    shrinkToFit: true,
    // Shrinking to fit multiplies the size by 3/4 each time.
    weightFactor: wholeSize,
  };
};

export const createRenderCloud =
  ({ wordCloud, loadFont }: CloudLibraries): RenderCloud =>
  (canvas, words, onDrawn, onFailed) => {
    let cancelled = false;
    let stop = (): void => undefined;
    const draw = (): void => {
      if (cancelled) {
        return;
      }
      canvas.addEventListener("wordcloudstop", onDrawn, { once: true });
      stop = () => {
        canvas.removeEventListener("wordcloudstop", onDrawn);
        wordCloud.stop();
      };
      wordCloud(canvas, options(words));
    };
    const text = words.map(([word]) => word).join("") + MEASURED_LETTERS;
    void loadFont(FONT_TO_READ, text).then(draw, () => {
      // Never drawn in another font: the picture would differ from reader to reader.
      if (!cancelled) {
        onFailed();
      }
    });
    return () => {
      cancelled = true;
      stop();
    };
  };
