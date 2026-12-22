import type { UnitRef } from "./units";

export const pngName = ({ type, key }: UnitRef, wordCount: number): string =>
  `wordcloud-${type}-${key}-${String(wordCount)}.png`.replaceAll(":", "-");
