/** The units of docs/design.md 3.2, as the public API of docs/api-design.md returns them. */
export const UNIT_TYPES = ["all", "source", "year", "article"] as const;

export type UnitType = (typeof UNIT_TYPES)[number];

export const isUnitType = (value: unknown): value is UnitType =>
  UNIT_TYPES.some((type) => type === value);

export interface UnitRef {
  readonly type: UnitType;
  readonly key: string;
}

export const ALL_UNIT: UnitRef = { type: "all", key: "all" };

export interface ListedUnit extends UnitRef {
  readonly label: string;
}

export interface UnitListing {
  readonly analyzedAt: string | null;
  readonly units: readonly ListedUnit[];
}

export type Word = readonly [word: string, frequency: number];

export interface UnitStats {
  readonly articleCount: number;
  readonly totalTokens: number;
  readonly distinctTokens: number;
}

export interface UnitDetail extends ListedUnit {
  readonly stats: UnitStats;
  readonly words: readonly Word[];
}
