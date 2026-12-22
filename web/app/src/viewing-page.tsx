import { useEffect, useMemo, useRef, useState, type JSX } from "react";
import { ArticleCombobox } from "./article-combobox";
import { cloudDescription } from "./cloud-description";
import type { RenderCloud } from "./cloud-renderer";
import { formatJapanTime } from "./japan-time";
import { pageSearch, readPageUrl } from "./page-url";
import { pngName } from "./png-name";
import type { PublicApi } from "./public-api";
import type { SavePng } from "./save-png";
import { Statistics } from "./statistics";
import { UnitSelect } from "./unit-select";
import { PANEL_ID, tabId, UnitTabs } from "./unit-tabs";
import {
  ALL_UNIT,
  UNIT_TYPES,
  type ListedUnit,
  type UnitRef,
  type Word,
} from "./units";
import { useLoaded } from "./use-loaded";
import { WordCloud } from "./word-cloud";
import { parseWordCount } from "./word-count";
import { WordCountField } from "./word-count-field";
import { WordTable } from "./word-table";

const findUnit = (
  units: readonly ListedUnit[],
  { type, key }: UnitRef,
): ListedUnit | undefined =>
  units.find((unit) => unit.type === type && unit.key === key);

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
  const units = listing.status === "ready" ? listing.value.units : [];
  const [shared] = useState(() => readPageUrl(window.location.search));
  const [requested, setRequested] = useState<UnitRef>(shared.unit);
  // All articles when the requested unit is not listed. The first unit covers the days on
  // which the API has no unit of all articles (docs/design.md 3.3).
  const selected =
    findUnit(units, requested) ?? findUnit(units, ALL_UNIT) ?? units[0];
  const selectedType = selected?.type ?? "all";
  const loadUnit = useMemo(
    () =>
      selected === undefined
        ? undefined
        : (signal: AbortSignal) => api.fetchUnit(selected, signal),
    [api, selected],
  );
  const unit = useLoaded(loadUnit);
  const detail = unit.status === "ready" ? unit.value : undefined;
  const [count, setCount] = useState({
    typed: String(shared.wordCount),
    // The last valid one, which the picture and the saved name keep.
    drawn: shared.wordCount,
  });
  const words = useMemo(
    () => detail?.words.slice(0, count.drawn),
    [detail, count.drawn],
  );
  useEffect(() => {
    if (selected !== undefined) {
      // Replaced, so that the back button leaves the page instead of undoing each change.
      window.history.replaceState(
        window.history.state,
        "",
        pageSearch({ unit: selected, wordCount: count.drawn }),
      );
    }
  }, [selected, count.drawn]);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [drawnWords, setDrawnWords] = useState<readonly Word[]>();
  // Compared while rendering: an effect would leave a moment in which the old or half
  // drawn picture could still be saved.
  const drawn = words !== undefined && drawnWords === words;
  const analyzedAt =
    listing.status === "ready" ? listing.value.analyzedAt : null;
  const unanalyzed = listing.status === "ready" && units.length === 0;
  let failed: (() => void) | undefined;
  if (listing.status === "failed") {
    failed = listing.retry;
  } else if (unit.status === "failed") {
    failed = unit.retry;
  }
  let progress = "";
  if (failed !== undefined || unanalyzed) {
    progress = "";
  } else if (detail === undefined) {
    progress = "読み込み中";
  } else if (!drawn) {
    progress = "描画中";
  }
  const unitsOfType = units.filter(({ type }) => type === selectedType);

  return (
    <>
      <header>
        <h1>Tech Blog Word Cloud</h1>
        {analyzedAt === null ? null : (
          <p>最終解析 {formatJapanTime(analyzedAt)}</p>
        )}
      </header>
      <main>
        <UnitTabs
          selected={selectedType}
          enabled={UNIT_TYPES.filter((type) =>
            units.some((each) => each.type === type),
          )}
          onSelect={(type) => {
            const first = units.find((each) => each.type === type);
            if (first !== undefined && type !== selectedType) {
              setRequested(first);
            }
          }}
        />
        <div
          id={PANEL_ID}
          className="panel"
          role="tabpanel"
          aria-labelledby={tabId(selectedType)}
        >
          <div className="controls">
            {selected?.type === "source" || selected?.type === "year" ? (
              <UnitSelect
                name={selected.type === "source" ? "媒体" : "年"}
                units={unitsOfType}
                selected={selected}
                onSelect={setRequested}
              />
            ) : null}
            {selected?.type === "article" ? (
              <ArticleCombobox
                units={unitsOfType}
                selected={selected}
                onSelect={setRequested}
              />
            ) : null}
            <WordCountField
              disabled={selected === undefined}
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
                if (canvas.current !== null && selected !== undefined) {
                  savePng(canvas.current, pngName(selected, count.drawn));
                }
              }}
            >
              PNG をダウンロード
            </button>
          </div>
          <p className="progress" role="status">
            {progress}
          </p>
          {unanalyzed ? <p className="notice">まだ解析されていません</p> : null}
          {failed === undefined ? null : (
            <div className="notice">
              <p role="alert">読み込めませんでした</p>
              <button type="button" className="reload" onClick={failed}>
                再読み込み
              </button>
            </div>
          )}
          {detail === undefined || words === undefined ? null : (
            <>
              <div className="card">
                <WordCloud
                  ref={canvas}
                  // Of the unit, however few of its words are drawn.
                  description={cloudDescription(detail.label, detail.words)}
                  words={words}
                  renderCloud={renderCloud}
                  onDrawn={setDrawnWords}
                />
              </div>
              <Statistics stats={detail.stats} />
            </>
          )}
          <WordTable words={words} />
        </div>
      </main>
    </>
  );
};
