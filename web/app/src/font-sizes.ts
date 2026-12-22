import { CANVAS_HEIGHT, CANVAS_WIDTH } from "./canvas-size";

const MIN_FONT_SIZE = 14;
const MAX_FONT_SIZE = 120;
// How much of the canvas each word of an equal size gets, to share it out by their number.
const AREA_SHARE = 8;

/**
 * The size in px of each word of docs/design.md 5, from the frequencies of the words to
 * draw. A word that does not fit is shrunk later, while it is drawn.
 */
export const fontSizes = (frequencies: readonly number[]): number[] => {
  const smallest = Math.min(...frequencies);
  const range = Math.max(...frequencies) - smallest;
  if (range === 0) {
    const shared = Math.sqrt(
      (CANVAS_WIDTH * CANVAS_HEIGHT) / (AREA_SHARE * frequencies.length),
    );
    const size = Math.min(MAX_FONT_SIZE, Math.max(MIN_FONT_SIZE, shared));
    return frequencies.map(() => size);
  }
  return frequencies.map(
    (frequency) =>
      MIN_FONT_SIZE +
      (MAX_FONT_SIZE - MIN_FONT_SIZE) *
        Math.sqrt((frequency - smallest) / range),
  );
};
