export type Word = [string, number];

/** Compares by Unicode code point; the default string comparison is by UTF-16 code unit. */
function compareCodePoints(a: string, b: string): number {
  const left = Array.from(a, (char) => char.codePointAt(0) ?? 0);
  const right = Array.from(b, (char) => char.codePointAt(0) ?? 0);
  const shared = Math.min(left.length, right.length);
  for (let index = 0; index < shared; index += 1) {
    const difference = (left[index] ?? 0) - (right[index] ?? 0);
    if (difference !== 0) {
      return difference;
    }
  }
  return left.length - right.length;
}

/** docs/design.md 3.2: by descending frequency, then by the word's code points. */
export function sortWords(words: readonly Word[]): Word[] {
  return words.toSorted(
    ([wordA, countA], [wordB, countB]) =>
      countB - countA || compareCodePoints(wordA, wordB),
  );
}
