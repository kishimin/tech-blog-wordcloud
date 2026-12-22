const folded = (text: string): string => text.normalize("NFKC").toLowerCase();

/** Whether a title has the text, whatever the width or case of either. */
export const titleMatches = (title: string, query: string): boolean =>
  folded(title).includes(folded(query));
