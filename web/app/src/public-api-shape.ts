/** Checks the responses of the public API of docs/api-design.md before the page uses them. */
import {
  isUnitType,
  type ListedUnit,
  type UnitDetail,
  type UnitListing,
  type UnitStats,
  type Word,
} from "./units";

type JsonObject = Readonly<Record<string, unknown>>;

const isObject = (value: unknown): value is JsonObject =>
  typeof value === "object" && value !== null;

const isTime = (value: unknown): value is string =>
  typeof value === "string" && !Number.isNaN(Date.parse(value));

const isListedUnit = (value: unknown): value is JsonObject & ListedUnit =>
  isObject(value) &&
  isUnitType(value.type) &&
  typeof value.key === "string" &&
  typeof value.label === "string";

const isStats = (value: unknown): value is UnitStats =>
  isObject(value) &&
  typeof value.articleCount === "number" &&
  typeof value.totalTokens === "number" &&
  typeof value.distinctTokens === "number";

const isWord = (value: unknown): value is Word =>
  Array.isArray(value) &&
  value.length === 2 &&
  typeof value[0] === "string" &&
  typeof value[1] === "number";

const unexpected = (): Error => new Error("unexpected response of the API");

export const readListing = (body: unknown): UnitListing => {
  if (
    !isObject(body) ||
    !(body.analyzedAt === null || isTime(body.analyzedAt)) ||
    !Array.isArray(body.units) ||
    !body.units.every(isListedUnit)
  ) {
    throw unexpected();
  }
  return {
    analyzedAt: body.analyzedAt,
    units: body.units.map(({ type, key, label }) => ({ type, key, label })),
  };
};

export const readUnit = (body: unknown): UnitDetail => {
  if (
    !isListedUnit(body) ||
    !isStats(body.stats) ||
    !Array.isArray(body.words) ||
    !body.words.every(isWord)
  ) {
    throw unexpected();
  }
  const { type, key, label, stats, words } = body;
  return { type, key, label, stats, words };
};
