import { useEffect, useMemo, useRef, useState, type JSX } from "react";
import { cloudDescription } from "./cloud-description";
import type { RenderCloud } from "./cloud-renderer";
import { PageFooter } from "./page-footer";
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
import { WordCloud, type DrawnCloud } from "./word-cloud";
import { WordCountField } from "./word-count-field";
import { WordTable } from "./word-table";

export const ViewingPage = ({
  api,
  renderCloud,
  savePng,
  reloadPage,
}: {
  readonly api: PublicApi;
  readonly renderCloud: RenderCloud;
  readonly savePng: SavePng;
  /** Loads the whole page again, which is the only way to read a failed font again. */
  readonly reloadPage: () => void;
}): JSX.Element => {
  const [shared] = useState(() => readPageUrl(window.location.search));
  const { listing, known, units, selected, choose, unit } = useUnitChoice(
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

  const [drawnCloud, setDrawnCloud] = useState<DrawnCloud>();
  // Compared while rendering: an effect would leave a moment in which the old or half
  // drawn picture could still be saved.
  const finished =
    words !== undefined && drawnCloud?.words === words ? drawnCloud : undefined;
  // Kept by the words, because other words may need other faces of the font, which may read.
  const [undrawnWords, setUndrawnWords] = useState<readonly Word[]>();
  const fontFailed = words !== undefined && undrawnWords === words;

  const unanalyzed = listing.status === "ready" && units.length === 0;
  let retry: (() => void) | undefined;
  // The list also after a unit failed, because the unit may be gone from it.
  if (listing.status === "failed" || unit.status === "failed") {
    retry = listing.retry;
  } else if (fontFailed) {
    retry = reloadPage;
  }
  let progress = "";
  if (retry === undefined && !unanalyzed) {
    if (detail === undefined) {
      progress = "読み込み中";
    } else if (finished === undefined) {
      progress = "描画中";
    }
  }
  const selectedType = selected?.type ?? "all";
  const panel = useRef<HTMLDivElement>(null);

  return (
    <>
      <PageHeader analyzedAt={known?.analyzedAt ?? null} />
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
          ref={panel}
          // Takes the focus when the button to read again goes away.
          tabIndex={-1}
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
              disabled={finished === undefined}
              onClick={() => {
                if (finished !== undefined && selected !== undefined) {
                  savePng(finished.canvas, pngName(selected, count.valid));
                }
              }}
            >
              PNG をダウンロード
            </button>
          </div>
          {/* Always here: a live region that comes with its text is not announced. */}
          <p className={unanalyzed ? "notice" : "progress"} role="status">
            {unanalyzed ? "まだ解析されていません" : progress}
          </p>
          {retry === undefined ? null : (
            <div className="notice">
              <p role="alert">読み込めませんでした</p>
              <button
                type="button"
                className="reload"
                onClick={() => {
                  panel.current?.focus();
                  retry();
                }}
              >
                再読み込み
              </button>
            </div>
          )}
          {detail === undefined || words === undefined ? null : (
            <>
              {fontFailed ? null : (
                <div className="card">
                  <WordCloud
                    // Of the unit, however few of its words are drawn.
                    description={cloudDescription(detail.label, detail.words)}
                    words={words}
                    renderCloud={renderCloud}
                    onDrawn={setDrawnCloud}
                    onFailed={setUndrawnWords}
                  />
                </div>
              )}
              <Statistics stats={detail.stats} />
            </>
          )}
          <WordTable words={words} />
        </div>
      </main>
      <PageFooter />
    </>
  );
};
