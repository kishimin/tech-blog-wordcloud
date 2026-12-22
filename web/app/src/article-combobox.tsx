import {
  useEffect,
  useId,
  useState,
  type JSX,
  type KeyboardEvent,
} from "react";
import { titleMatches } from "./title-match";
import type { ListedUnit } from "./units";

interface Popup {
  /** What has been typed since it opened, if anything. */
  readonly query: string | undefined;
  /** The match the arrows are on, or -1. */
  readonly active: number;
}

const NONE = -1;

const stepped = (active: number, key: string, count: number): number => {
  if (key === "ArrowDown") {
    return (active + 1) % count;
  }
  return active <= 0 ? count - 1 : active - 1;
};

/** The choice of an article by a part of its title (the WAI-ARIA combobox pattern). */
export const ArticleCombobox = ({
  units,
  selected,
  onSelect,
}: {
  readonly units: readonly ListedUnit[];
  readonly selected: ListedUnit;
  readonly onSelect: (unit: ListedUnit) => void;
}): JSX.Element => {
  const id = useId();
  const listId = `${id}-list`;
  const [popup, setPopup] = useState<Popup>();
  const matches =
    popup === undefined
      ? []
      : units.filter(({ label }) => titleMatches(label, popup.query ?? ""));
  const expanded = matches.length > 0;
  const activeId =
    popup === undefined || popup.active === NONE
      ? undefined
      : `${listId}-${String(popup.active)}`;

  useEffect(() => {
    if (activeId !== undefined) {
      document.getElementById(activeId)?.scrollIntoView({ block: "nearest" });
    }
  }, [activeId]);

  const open = (): void => {
    setPopup({ query: undefined, active: NONE });
  };
  const close = (): void => {
    setPopup(undefined);
  };
  const choose = (unit: ListedUnit): void => {
    close();
    onSelect(unit);
  };
  const handleKey = (event: KeyboardEvent): void => {
    // Enter and the arrows belong to the input method while it composes Japanese.
    if (event.nativeEvent.isComposing) {
      return;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (popup === undefined) {
        open();
      } else if (expanded) {
        setPopup({
          ...popup,
          active: stepped(popup.active, event.key, matches.length),
        });
      }
      return;
    }
    if (event.key === "Enter") {
      const match = matches[popup?.active ?? NONE];
      if (match !== undefined) {
        event.preventDefault();
        choose(match);
      }
      return;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      close();
    }
  };

  return (
    <div className="field unit-choice combobox">
      <label htmlFor={id}>記事（題名で検索）</label>
      <input
        id={id}
        type="text"
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={expanded}
        aria-controls={expanded ? listId : undefined}
        aria-activedescendant={activeId}
        value={popup?.query ?? selected.label}
        onChange={(event) => {
          setPopup({ query: event.target.value, active: NONE });
        }}
        onClick={(event) => {
          if (popup === undefined) {
            // So that typing replaces the title instead of adding to it.
            event.currentTarget.select();
            open();
          }
        }}
        onKeyDown={handleKey}
        onBlur={close}
      />
      {expanded ? (
        <div
          id={listId}
          className="options"
          role="listbox"
          aria-label="記事の候補"
          tabIndex={-1}
          // A press must not move the focus, whose loss would close the list first.
          onMouseDown={(event) => {
            event.preventDefault();
          }}
        >
          {matches.map((unit, index) => (
            <button
              key={unit.key}
              id={`${listId}-${String(index)}`}
              type="button"
              role="option"
              tabIndex={-1}
              aria-selected={index === popup?.active}
              onClick={() => {
                choose(unit);
              }}
            >
              {unit.label}
            </button>
          ))}
        </div>
      ) : null}
      <div className="no-match" aria-live="polite">
        {popup !== undefined && !expanded ? "一致する記事がありません" : ""}
      </div>
    </div>
  );
};
