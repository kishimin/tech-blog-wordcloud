import { useEffect, type JSX, type RefObject } from "react";
import { CANVAS_HEIGHT, CANVAS_WIDTH } from "./canvas-size";
import { cloudDescription } from "./cloud-description";
import type { RenderCloud } from "./cloud-renderer";
import type { Word } from "./units";

export const WordCloud = ({
  ref,
  label,
  words,
  renderCloud,
  onDrawn,
}: {
  readonly ref: RefObject<HTMLCanvasElement | null>;
  readonly label: string;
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
      aria-label={cloudDescription(label, words)}
      width={CANVAS_WIDTH}
      height={CANVAS_HEIGHT}
    />
  );
};
