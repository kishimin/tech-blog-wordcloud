import { useCallback, type JSX } from "react";
import { CANVAS_HEIGHT, CANVAS_WIDTH } from "./canvas-size";
import type { RenderCloud } from "./cloud-renderer";
import type { Word } from "./units";

/** A canvas whose drawing has ended, and the words that are on it. */
export interface DrawnCloud {
  readonly canvas: HTMLCanvasElement;
  readonly words: readonly Word[];
}

export const WordCloud = ({
  description,
  words,
  renderCloud,
  onDrawn,
  onFailed,
}: {
  /** The text alternative of the picture. */
  readonly description: string;
  readonly words: readonly Word[];
  readonly renderCloud: RenderCloud;
  readonly onDrawn: (cloud: DrawnCloud) => void;
  /** Told the words that could not be drawn. */
  readonly onFailed: (words: readonly Word[]) => void;
}): JSX.Element => {
  // Draws on the canvas when it appears and when the words change, and cancels before that
  // and when the canvas goes away.
  const draw = useCallback(
    (canvas: HTMLCanvasElement) =>
      renderCloud(
        canvas,
        words,
        () => {
          onDrawn({ canvas, words });
        },
        () => {
          onFailed(words);
        },
      ),
    [words, renderCloud, onDrawn, onFailed],
  );
  return (
    <canvas
      ref={draw}
      className="word-cloud"
      role="img"
      aria-label={description}
      width={CANVAS_WIDTH}
      height={CANVAS_HEIGHT}
    />
  );
};
