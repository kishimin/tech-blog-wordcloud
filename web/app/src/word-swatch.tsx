import type { JSX } from "react";
import { wordColor } from "./word-color";

export const WordSwatch = ({
  word,
  rank,
  wordCount,
}: {
  readonly word: string;
  readonly rank: number;
  readonly wordCount: number;
}): JSX.Element => (
  <span style={{ color: wordColor(rank, wordCount) }}>{word}</span>
);
