/** The part of wordcloud2.js that the page uses. The package has no types of its own. */
declare module "wordcloud" {
  export interface WordCloudOptions {
    /** `[word, size in px, rank]`. The library shrinks the sizes in place. */
    list: [word: string, size: number, rank: number][];
    color: (
      word: string,
      weight: number,
      fontSize: number,
      distance: number,
      theta: number,
      /** What follows the word and the size in the entry of the list. */
      extra: readonly [rank: number],
    ) => string;
    backgroundColor: string;
    fontFamily: string;
    fontWeight: string;
    rotateRatio: number;
    shuffle: boolean;
    shrinkToFit: boolean;
    /** The size to draw in px, from the size in the list. */
    weightFactor?: (size: number) => number;
  }

  export interface WordCloud {
    /** Draws over many turns, and tells the end by `wordcloudstop` on the canvas. */
    (canvas: HTMLElement, options: WordCloudOptions): void;
    stop: () => void;
  }

  const wordCloud: WordCloud;
  export default wordCloud;
}
