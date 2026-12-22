import { useCallback, useMemo, type JSX } from "react";
import type { RenderCloud } from "./cloud-renderer";
import { formatJapanTime } from "./japan-time";
import type { PublicApi } from "./public-api";
import type { SavePng } from "./save-png";
import { Statistics } from "./statistics";
import { ALL_UNIT } from "./units";
import { useLoaded } from "./use-loaded";
import { WordCloud } from "./word-cloud";
import { DEFAULT_WORD_COUNT } from "./word-count";

export const ViewingPage = ({
  api,
  renderCloud,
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
  const words = useMemo(
    () => detail?.words.slice(0, DEFAULT_WORD_COUNT),
    [detail],
  );
  const analyzedAt =
    listing.status === "ready" ? listing.value.analyzedAt : null;

  return (
    <>
      <header>
        <h1>Tech Blog Word Cloud</h1>
        {analyzedAt === null ? null : (
          <p>最終解析 {formatJapanTime(analyzedAt)}</p>
        )}
      </header>
      <main>
        <p role="status">{detail === undefined ? "読み込み中" : ""}</p>
        {detail === undefined || words === undefined ? null : (
          <>
            <div className="card">
              <WordCloud
                label={detail.label}
                words={words}
                renderCloud={renderCloud}
              />
            </div>
            <Statistics stats={detail.stats} />
          </>
        )}
      </main>
    </>
  );
};
