import { useEffect, useRef, type JSX } from "react";
import { CANVAS_HEIGHT, CANVAS_WIDTH } from "./canvas-size";
import { cloudDescription } from "./cloud-description";
import type { RenderCloud } from "./cloud-renderer";
import type { Word } from "./units";

export const WordCloud = ({
  label,
  words,
  renderCloud,
}: {
  readonly label: string;
  readonly words: readonly Word[];
  readonly renderCloud: RenderCloud;
}): JSX.Element => {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (canvas.current === null) {
      return;
    }
    return renderCloud(canvas.current, words, () => undefined);
  }, [words, renderCloud]);
  return (
    <canvas
      ref={canvas}
      className="word-cloud"
      role="img"
      aria-label={cloudDescription(label, words)}
      width={CANVAS_WIDTH}
      height={CANVAS_HEIGHT}
    />
  );
};
