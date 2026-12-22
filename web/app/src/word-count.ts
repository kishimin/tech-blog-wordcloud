export const MIN_WORD_COUNT = 1;
export const MAX_WORD_COUNT = 300;
export const DEFAULT_WORD_COUNT = 100;

// From a full-width digit to its ASCII one. NFKC would do it too, but would also turn
// characters such as a circled digit, which are not digits to the reader, into numbers.
const FULL_WIDTH_OFFSET = 0xfee0;

/** The word count a text stands for, or undefined when it is not an integer in range. */
export const parseWordCount = (text: string): number | undefined => {
  const digits = text
    .trim()
    .replace(/[０-９]/g, (digit) =>
      String.fromCharCode(digit.charCodeAt(0) - FULL_WIDTH_OFFSET),
    );
  if (!/^[0-9]+$/.test(digits)) {
    return undefined;
  }
  const count = Number(digits);
  return count >= MIN_WORD_COUNT && count <= MAX_WORD_COUNT ? count : undefined;
};
