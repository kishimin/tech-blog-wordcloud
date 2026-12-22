import { ALL_UNIT, isUnitType, type UnitRef } from "./units";
import { DEFAULT_WORD_COUNT, parseWordCount } from "./word-count";

/** What the URL of the page keeps, so that a shared link shows the same picture. */
export interface PageView {
  readonly unit: UnitRef;
  readonly wordCount: number;
}

export const readPageUrl = (search: string): PageView => {
  const query = new URLSearchParams(search);
  const type = query.get("type");
  const key = query.get("key");
  return {
    // Whether such a unit exists is only known once the list is read.
    unit: isUnitType(type) && key ? { type, key } : ALL_UNIT,
    wordCount:
      parseWordCount(query.get("limit") ?? "") ?? DEFAULT_WORD_COUNT,
  };
};

export const pageSearch = ({ unit, wordCount }: PageView): string =>
  `?${new URLSearchParams({
    type: unit.type,
    key: unit.key,
    limit: String(wordCount),
  }).toString()}`;
