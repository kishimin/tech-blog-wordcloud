import { CANVAS_HEIGHT, CANVAS_WIDTH } from "./canvas-size";
import type { Word } from "./units";

const MAX_FONT_SIZE = 120;
const MIN_FONT_SIZE = 14;
// Below it the sizes can no longer tell the frequencies apart.
const LOWEST_LARGEST_SIZE = 2;
/** The words around a word keep a cell of the library's grid away from it. */
const MARGIN = 8;
// Chosen by trial: no word of the distributions of #20 had to be shrunk, and the cloud of
// ordinary text kept its look.
const ROOM = 0.7 * CANVAS_WIDTH * CANVAS_HEIGHT;
const LAST_NARROW_LETTER = "\u00ff";
const NARROW_LETTER_WIDTH = 0.6;

/**
 * The width of a word at a size of 1px. It is estimated, because a measured one would depend
 * on whether the font has been read.
 */
const widthOf = (word: string): number =>
  Array.from(word, (letter) =>
    letter <= LAST_NARROW_LETTER ? NARROW_LETTER_WIDTH : 1,
  ).reduce((sum, width) => sum + width, 0);

/**
 * The size in whole px of each word of docs/design.md 5: as large as the words together fit
 * on the image. Shrinking them one by one while they are drawn takes seconds.
 */
export const fontSizes = (words: readonly Word[]): number[] => {
  const frequencies = words.map(([, frequency]) => frequency);
  const lowest = Math.min(...frequencies);
  const range = Math.max(...frequencies) - lowest;
  const measured = words.map(([word, frequency]) => ({
    width: widthOf(word),
    /** Where its frequency lies between the lowest (0) and the highest (1). */
    position: range === 0 ? 1 : Math.sqrt((frequency - lowest) / range),
  }));

  const sizedUpTo = (largest: number) => {
    const smallest = Math.min(MIN_FONT_SIZE, largest / 2);
    return measured.map(({ width, position }) => ({
      width,
      // Whole, because Chromium reuses a font of a close size: a fraction would be drawn
      // with whichever was used before, and the same words would not always give the same
      // image.
      size: Math.round(smallest + (largest - smallest) * position),
    }));
  };
  const fits = (largest: number): boolean =>
    sizedUpTo(largest).reduce(
      (area, { width, size }) =>
        area + (size * width + MARGIN) * (size + MARGIN),
      0,
    ) <= ROOM;

  let largest = MAX_FONT_SIZE;
  while (largest > LOWEST_LARGEST_SIZE && !fits(largest)) {
    largest -= 1;
  }
  return sizedUpTo(largest).map(({ size }) => size);
};
