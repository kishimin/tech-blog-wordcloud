import { useState, type JSX } from "react";

export interface SectionLink {
  readonly id: string;
  readonly title: string;
}

export const SectionNav = ({
  sections,
}: {
  readonly sections: readonly SectionLink[];
}): JSX.Element => {
  const [current, setCurrent] = useState(
    () =>
      sections.find(({ id }) => `#${id}` === window.location.hash)?.id ??
      sections[0]?.id,
  );
  return (
    <nav aria-label="節の一覧">
      {sections.map(({ id, title }) => (
        <a
          key={id}
          href={`#${id}`}
          aria-current={id === current ? "location" : undefined}
          onClick={() => {
            setCurrent(id);
          }}
        >
          {title}
        </a>
      ))}
    </nav>
  );
};
