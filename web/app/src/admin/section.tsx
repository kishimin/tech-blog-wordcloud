import { useRef, type JSX, type ReactNode } from "react";
import type { useLoaded } from "../use-loaded";

export type Source<T> = ReturnType<typeof useLoaded<T>>;

/** What was read last, also while it is being read again. */
export const valueOf = <T,>(source: Source<T>): T | undefined =>
  source.status === "ready" ? source.value : source.last;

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
  const value = valueOf(source);
  const titleId = `${id}-title`;
  return (
    <section
      ref={section}
      id={id}
      className="section"
      aria-labelledby={titleId}
      // Takes the focus when the button to read again goes away.
      tabIndex={-1}
    >
      <div className="section-header">
        <h2 id={titleId}>{title}</h2>
        {action}
      </div>
      {before}
      {source.status === "failed" ? (
        <div className="load-failure">
          <p role="alert">読み込めませんでした</p>
          <button
            type="button"
            className="secondary"
            onClick={() => {
              section.current?.focus();
              source.retry();
            }}
          >
            再読み込み
          </button>
        </div>
      ) : null}
      {value === undefined
        ? source.status === "loading" && <p className="progress">読み込み中</p>
        : children(value)}
      {after}
    </section>
  );
};
