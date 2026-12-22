import { useCallback, useMemo, useRef, useState, type JSX } from "react";
import type { RenderCloud } from "./cloud-renderer";
import { formatJapanTime } from "./japan-time";
import { pngName } from "./png-name";
import type { PublicApi } from "./public-api";
import type { SavePng } from "./save-png";
import { Statistics } from "./statistics";
import { ALL_UNIT, type Word } from "./units";
import { useLoaded } from "./use-loaded";
import { WordCloud } from "./word-cloud";
import { DEFAULT_WORD_COUNT, parseWordCount } from "./word-count";
import { WordCountField } from "./word-count-field";

export const ViewingPage = ({
  api,
  renderCloud,
  savePng,
}: {
  readonly api: PublicApi;
  readonly renderCloud: RenderCloud;
  readonly savePng: SavePng;
}): JSX.Element => {
  const listing = useLoaded(api.fetchUnits);
  const loadUnit = useCallback(
    (signal: AbortSignal) => api.fetchUnit(ALL_UNIT, signal),
    [api],
  );
  const unit = useLoaded(loadUnit);
  const detail = unit.status === "ready" ? unit.value : undefined;
  const [count, setCount] = useState({
    typed: String(DEFAULT_WORD_COUNT),
    // The last valid one, which the picture and the saved name keep.
    drawn: DEFAULT_WORD_COUNT,
  });
  const words = useMemo(
    () => detail?.words.slice(0, count.drawn),
    [detail, count.drawn],
  );
  const canvas = useRef<HTMLCanvasElement>(null);
  const [drawnWords, setDrawnWords] = useState<readonly Word[]>();
  // Compared while rendering: an effect would leave a moment in which the old or half
  // drawn picture could still be saved.
  const drawn = words !== undefined && drawnWords === words;
  const analyzedAt =
    listing.status === "ready" ? listing.value.analyzedAt : null;
  let progress = "";
  if (detail === undefined) {
    progress = "読み込み中";
  } else if (!drawn) {
    progress = "描画中";
  }

  return (
    <>
      <header>
        <h1>Tech Blog Word Cloud</h1>
        {analyzedAt === null ? null : (
          <p>最終解析 {formatJapanTime(analyzedAt)}</p>
        )}
      </header>
      <main>
        <div className="controls">
          <WordCountField
            value={count.typed}
            invalid={parseWordCount(count.typed) === undefined}
            onChange={(typed) => {
              setCount((previous) => ({
                typed,
                drawn: parseWordCount(typed) ?? previous.drawn,
              }));
            }}
          />
          <button
            type="button"
            className="download"
            disabled={!drawn}
            onClick={() => {
              if (canvas.current !== null) {
                savePng(canvas.current, pngName(ALL_UNIT, count.drawn));
              }
            }}
          >
            PNG をダウンロード
          </button>
        </div>
        <p role="status">{progress}</p>
        {detail === undefined || words === undefined ? null : (
          <>
            <div className="card">
              <WordCloud
                ref={canvas}
                label={detail.label}
                words={words}
                renderCloud={renderCloud}
                onDrawn={setDrawnWords}
              />
            </div>
            <Statistics stats={detail.stats} />
          </>
        )}
      </main>
    </>
  );
};
