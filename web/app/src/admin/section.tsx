import { useLayoutEffect, useRef, type JSX, type ReactNode } from "react";
import type { Source } from "./use-source";

const LoadFailure = ({
  onRetry,
  onFocusLost,
}: {
  readonly onRetry: () => void;
  /** Called when this goes away with the focus in it. */
  readonly onFocusLost: () => void;
}): JSX.Element => {
  const box = useRef<HTMLDivElement>(null);
  const focusLost = useRef(onFocusLost);
  useLayoutEffect(() => {
    const element = box.current;
    const giveFocusAway = focusLost.current;
    return () => {
      if (element?.contains(document.activeElement) === true) {
        giveFocusAway();
      }
    };
  }, []);
  return (
    <div ref={box} className="load-failure">
      <p role="alert">読み込めませんでした</p>
      <button type="button" className="secondary" onClick={onRetry}>
        再読み込み
      </button>
    </div>
  );
};

/** One card of the site. `children` shows what `source` read. */
export const Section = <T,>({
  id,
  title,
  source,
  action,
  before,
  after,
  children,
}: {
  readonly id: string;
  readonly title: string;
  readonly source: Source<T>;
  readonly action?: ReactNode;
  /** Around what `source` read. They stay while it is not read, so that no input is lost. */
  readonly before?: ReactNode;
  readonly after?: ReactNode;
  readonly children: (value: T) => ReactNode;
}): JSX.Element => {
  const section = useRef<HTMLElement>(null);
  const titleId = `${id}-title`;
  return (
    <section
      ref={section}
      id={id}
      className="section"
      aria-labelledby={titleId}
      // Takes the focus when what had it goes away.
      tabIndex={-1}
    >
      <div className="section-header">
        <h2 id={titleId}>{title}</h2>
        {action}
      </div>
      {before}
      {source.failed ? (
        <LoadFailure
          onRetry={source.retry}
          onFocusLost={() => {
            section.current?.focus();
          }}
        />
      ) : null}
      {source.value === undefined
        ? source.loading && <p className="progress">読み込み中</p>
        : children(source.value)}
      {after}
    </section>
  );
};
