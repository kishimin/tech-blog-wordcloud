import { useEffect, type JSX } from "react";
import { formatJapanShortTime } from "../japan-time";
import { REASON_LABELS, STATUS_LABELS } from "./labels";
import { Section } from "./section";
import type { Run } from "./settings";
import type { Source } from "./use-source";

const REFRESH_MS = 30_000;

const hasEnded = ({ status }: Run): boolean =>
  status === "success" || status === "failure";

export const RunsSection = ({
  id,
  runs,
  outdated,
  busy,
  onUpdate,
}: {
  readonly id: string;
  readonly runs: Source<readonly Run[]>;
  /** The list as it was before the last change, which lacks the request of that change. */
  readonly outdated: readonly Run[] | undefined;
  readonly busy: boolean;
  readonly onUpdate: () => void;
}): JSX.Element => {
  const { value, retry } = runs;
  useEffect(() => {
    const timer = setInterval(retry, REFRESH_MS);
    return () => {
      clearInterval(timer);
    };
  }, [retry]);
  return (
    <Section
      id={id}
      title="解析の状態"
      source={runs}
      action={
        <button
          type="button"
          className="primary"
          disabled={busy || value === outdated || !value?.every(hasEnded)}
          onClick={onUpdate}
        >
          今すぐ更新
        </button>
      }
    >
      {(listed) =>
        listed.length === 0 ? (
          <p className="empty">まだ解析の依頼がありません</p>
        ) : (
          <div className="table-frame">
            <table>
              <thead>
                <tr>
                  <th scope="col">日時</th>
                  <th scope="col">きっかけ</th>
                  <th scope="col">状態</th>
                  <th scope="col">実行</th>
                </tr>
              </thead>
              <tbody>
                {listed.map((run, index) => (
                  // Requests have no name of their own, and the rows keep no state.
                  <tr key={index}>
                    <td>{formatJapanShortTime(run.requestedAt)}</td>
                    <td>{REASON_LABELS[run.reason]}</td>
                    <td className={`status-${run.status}`}>
                      <span aria-hidden="true">
                        {STATUS_LABELS[run.status].mark}{" "}
                      </span>
                      {STATUS_LABELS[run.status].text}
                    </td>
                    <td>
                      {run.url === null ? null : (
                        <a href={run.url}>GitHub で見る</a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      }
    </Section>
  );
};
