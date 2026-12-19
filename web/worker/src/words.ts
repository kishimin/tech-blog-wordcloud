export type Word = [string, number];

/**
 * Compares by Unicode code point; the default string comparison is by UTF-16 code unit.
 * It walks both strings in step and builds nothing, because a sort calls it for every pair
 * and arrays made here took most of the time of registering a big blog.
 */
function compareCodePoints(a: string, b: string): number {
  const shared = Math.min(a.length, b.length);
  let index = 0;
  while (index < shared) {
    const left = a.codePointAt(index) ?? 0;
    const right = b.codePointAt(index) ?? 0;
    if (left !== right) {
      return left - right;
    }
    // Both are the same code point, so both take the same number of code units.
    index += left > 0xffff ? 2 : 1;
  }
  return a.length - b.length;
}

/** docs/design.md 3.2: by descending frequency, then by the word's code points. */
export function sortWords(words: readonly Word[]): Word[] {
  return words.toSorted(
    ([wordA, countA], [wordB, countB]) =>
      countB - countA || compareCodePoints(wordA, wordB),
  );
}
