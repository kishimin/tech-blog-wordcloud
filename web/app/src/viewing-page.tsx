import { useEffect, useMemo, useRef, useState, type JSX } from "react";
import { cloudDescription } from "./cloud-description";
import type { RenderCloud } from "./cloud-renderer";
import { PageHeader } from "./page-header";
import { pageSearch, readPageUrl } from "./page-url";
import { pngName } from "./png-name";
import type { PublicApi } from "./public-api";
import type { SavePng } from "./save-png";
import { Statistics } from "./statistics";
import { UnitPicker } from "./unit-picker";
import { PANEL_ID, tabId, UnitTabs } from "./unit-tabs";
import { UNIT_TYPES, type Word } from "./units";
import { useUnitChoice } from "./use-unit-choice";
import { useWordCount } from "./use-word-count";
import { WordCloud } from "./word-cloud";
import { WordCountField } from "./word-count-field";
import { WordTable } from "./word-table";

export const ViewingPage = ({
  api,
  renderCloud,
  savePng,
}: {
  readonly api: PublicApi;
  readonly renderCloud: RenderCloud;
  readonly savePng: SavePng;
}): JSX.Element => {
  const [shared] = useState(() => readPageUrl(window.location.search));
  const { listing, units, selected, choose, unit } = useUnitChoice(
    api,
    shared.unit,
  );
  const count = useWordCount(shared.wordCount);
  const detail = unit.status === "ready" ? unit.value : undefined;
  const words = useMemo(
    () => detail?.words.slice(0, count.valid),
    [detail, count.valid],
  );

  useEffect(() => {
    if (selected !== undefined) {
      // Replaced, so that the back button leaves the page instead of undoing each change.
      window.history.replaceState(
        window.history.state,
        "",
        pageSearch({ unit: selected, wordCount: count.valid }),
      );
    }
  }, [selected, count.valid]);

  const canvas = useRef<HTMLCanvasElement>(null);
  const [drawnWords, setDrawnWords] = useState<readonly Word[]>();
  // Compared while rendering: an effect would leave a moment in which the old or half
  // drawn picture could still be saved.
  const drawn = words !== undefined && drawnWords === words;

  const unanalyzed = listing.status === "ready" && units.length === 0;
  let retry: (() => void) | undefined;
  if (listing.status === "failed") {
    retry = listing.retry;
  } else if (unit.status === "failed") {
    retry = unit.retry;
  }
  let progress = "";
  if (retry === undefined && !unanalyzed) {
    if (detail === undefined) {
      progress = "読み込み中";
    } else if (!drawn) {
      progress = "描画中";
    }
  }
  const selectedType = selected?.type ?? "all";

  return (
    <>
      <PageHeader
        analyzedAt={
          listing.status === "ready" ? listing.value.analyzedAt : null
        }
      />
      <main>
        <UnitTabs
          selected={selectedType}
          enabled={UNIT_TYPES.filter((type) =>
            units.some((each) => each.type === type),
          )}
          onSelect={(type) => {
            const first = units.find((each) => each.type === type);
            if (first !== undefined && type !== selectedType) {
              choose(first);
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
            <UnitPicker units={units} selected={selected} onSelect={choose} />
            <WordCountField
              disabled={selected === undefined}
              value={count.typed}
              invalid={count.invalid}
              onChange={count.type}
            />
            <button
              type="button"
              className="download"
              disabled={!drawn}
              onClick={() => {
                if (canvas.current !== null && selected !== undefined) {
                  savePng(canvas.current, pngName(selected, count.valid));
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
          {retry === undefined ? null : (
            <div className="notice">
              <p role="alert">読み込めませんでした</p>
              <button type="button" className="reload" onClick={retry}>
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
