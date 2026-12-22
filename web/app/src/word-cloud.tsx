import { useEffect, type JSX, type RefObject } from "react";
import { CANVAS_HEIGHT, CANVAS_WIDTH } from "./canvas-size";
import type { RenderCloud } from "./cloud-renderer";
import type { Word } from "./units";

export const WordCloud = ({
  ref,
  description,
  words,
  renderCloud,
  onDrawn,
}: {
  readonly ref: RefObject<HTMLCanvasElement | null>;
  /** The text alternative of the picture. */
  readonly description: string;
  readonly words: readonly Word[];
  readonly renderCloud: RenderCloud;
  /** Called with the words whose drawing has ended. */
  readonly onDrawn: (words: readonly Word[]) => void;
}): JSX.Element => {
  useEffect(() => {
    if (ref.current === null) {
      return;
    }
    return renderCloud(ref.current, words, () => {
      onDrawn(words);
    });
  }, [ref, words, renderCloud, onDrawn]);
  return (
    <canvas
      ref={ref}
      className="word-cloud"
      role="img"
      aria-label={description}
      width={CANVAS_WIDTH}
      height={CANVAS_HEIGHT}
    />
  );
};
