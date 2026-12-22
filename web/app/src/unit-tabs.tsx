import { useRef, type JSX, type KeyboardEvent } from "react";
import { UNIT_TYPES, type UnitType } from "./units";

const TAB_NAMES: Record<UnitType, string> = {
  all: "全記事",
  source: "媒体",
  year: "年",
  article: "記事",
};

export const tabId = (type: UnitType): string => `unit-tab-${type}`;
export const PANEL_ID = "unit-panel";

/** The tab the key moves to from `current`, among those that can be chosen. */
const tabAfter = (
  key: string,
  current: UnitType,
  enabled: readonly UnitType[],
): UnitType | undefined => {
  const index = enabled.indexOf(current);
  const targets = new Map<string, UnitType | undefined>([
    ["ArrowRight", enabled[(index + 1) % enabled.length]],
    ["ArrowLeft", enabled.at(index - 1)],
    ["Home", enabled[0]],
    ["End", enabled.at(-1)],
  ]);
  return targets.get(key);
};

export const UnitTabs = ({
  selected,
  enabled,
  onSelect,
}: {
  readonly selected: UnitType;
  /** The types that have a unit. */
  readonly enabled: readonly UnitType[];
  readonly onSelect: (type: UnitType) => void;
}): JSX.Element => {
  const tabs = useRef(new Map<UnitType, HTMLButtonElement | null>());
  const move = (event: KeyboardEvent): void => {
    // With a modifier, the key is a shortcut of the browser, such as going back.
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
      return;
    }
    const target = tabAfter(event.key, selected, enabled);
    if (target === undefined) {
      return;
    }
    // Home and End would also scroll the page.
    event.preventDefault();
    tabs.current.get(target)?.focus();
    onSelect(target);
  };
  return (
    <div className="tabs" role="tablist" aria-label="単位の種類">
      {UNIT_TYPES.map((type) => (
        <button
          key={type}
          ref={(element) => {
            tabs.current.set(type, element);
          }}
          id={tabId(type)}
          type="button"
          role="tab"
          aria-selected={type === selected}
          aria-controls={PANEL_ID}
          tabIndex={type === selected ? 0 : -1}
          disabled={!enabled.includes(type)}
          onClick={() => {
            onSelect(type);
          }}
          onKeyDown={move}
        >
          {TAB_NAMES[type]}
        </button>
      ))}
    </div>
  );
};
