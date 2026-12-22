import { useId, type JSX } from "react";
import type { ListedUnit } from "./units";

/** The choice of a medium or of a year. */
export const UnitSelect = ({
  name,
  units,
  selected,
  onSelect,
}: {
  readonly name: string;
  readonly units: readonly ListedUnit[];
  readonly selected: ListedUnit;
  readonly onSelect: (unit: ListedUnit) => void;
}): JSX.Element => {
  const id = useId();
  return (
    <div className="field unit-choice">
      <label htmlFor={id}>{name}</label>
      <select
        id={id}
        value={selected.key}
        onChange={(event) => {
          const unit = units.find(({ key }) => key === event.target.value);
          if (unit !== undefined) {
            onSelect(unit);
          }
        }}
      >
        {units.map(({ key, label }) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
    </div>
  );
};
