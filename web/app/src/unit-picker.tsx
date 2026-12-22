import type { JSX } from "react";
import { ArticleCombobox } from "./article-combobox";
import { UnitSelect } from "./unit-select";
import type { ListedUnit } from "./units";

/** The choice of a unit among those of the same type, which all articles do not need. */
export const UnitPicker = ({
  units,
  selected,
  onSelect,
}: {
  readonly units: readonly ListedUnit[];
  readonly selected: ListedUnit | undefined;
  readonly onSelect: (unit: ListedUnit) => void;
}): JSX.Element | null => {
  if (selected === undefined || selected.type === "all") {
    return null;
  }
  const choices = units.filter(({ type }) => type === selected.type);
  return selected.type === "article" ? (
    <ArticleCombobox units={choices} selected={selected} onSelect={onSelect} />
  ) : (
    <UnitSelect
      name={selected.type === "source" ? "媒体" : "年"}
      units={choices}
      selected={selected}
      onSelect={onSelect}
    />
  );
};
