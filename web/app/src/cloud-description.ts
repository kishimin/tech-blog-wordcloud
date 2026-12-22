import type { Word } from "./units";

const DESCRIBED_WORDS = 5;

/** The text alternative of the picture: the unit and its most frequent words. */
export const cloudDescription = (
  label: string,
  words: readonly Word[],
): string => {
  const top = words.slice(0, DESCRIBED_WORDS).map(([word]) => word);
  return top.length === 0
    ? label
    : `${label}のワードクラウド。頻度の上位は${top.join("、")}`;
};
