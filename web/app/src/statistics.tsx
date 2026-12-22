import type { JSX } from "react";
import type { UnitStats } from "./units";

const NAMES = [
  ["articleCount", "記事数"],
  ["totalTokens", "延べ語数"],
  ["distinctTokens", "異なり語数"],
] as const;

export const Statistics = ({
  stats,
}: {
  readonly stats: UnitStats;
}): JSX.Element => (
  <dl className="statistics" role="group" aria-label="統計">
    {NAMES.map(([key, name]) => (
      <div key={key}>
        <dt>{name}</dt>
        <dd>{stats[key].toLocaleString("en-US")}</dd>
      </div>
    ))}
  </dl>
);
