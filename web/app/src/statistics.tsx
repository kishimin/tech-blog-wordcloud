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
  // The group is around the list: a role on the list itself would hide its terms.
  <div role="group" aria-label="統計">
    <dl className="statistics">
      {NAMES.map(([key, name]) => (
        <div key={key}>
          <dt>{name}</dt>
          <dd>{stats[key].toLocaleString("en-US")}</dd>
        </div>
      ))}
    </dl>
  </div>
);
