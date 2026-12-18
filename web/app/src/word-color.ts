const CHANNEL_MAX = 255;

/**
 * The colormap `cool` of docs/design.md 5: the most frequent word is cyan and
 * the least frequent magenta. `rank` starts at 0.
 */
export const wordColor = (rank: number, wordCount: number): string => {
  const position = rank / Math.max(wordCount - 1, 1);
  const red = CHANNEL_MAX * position;
  const green = CHANNEL_MAX * (1 - position);
  return `rgb(${String(red)}, ${String(green)}, ${String(CHANNEL_MAX)})`;
};
