/** Checks the responses of the admin API of docs/api-design.md before the page uses them. */
import { POS_LABELS, REASON_LABELS, STATUS_LABELS } from "./labels";
import type { Entry, Run, Settings } from "./settings";

type JsonObject = Readonly<Record<string, unknown>>;

const isObject = (value: unknown): value is JsonObject =>
  typeof value === "object" && value !== null;

const isKeyOf = <T extends object>(
  labels: T,
  value: unknown,
): value is keyof T & string =>
  typeof value === "string" && Object.hasOwn(labels, value);

const isSettings = (value: unknown): value is Settings =>
  isObject(value) &&
  typeof value.qiitaUserId === "string" &&
  typeof value.zennUsername === "string" &&
  Array.isArray(value.includedPos) &&
  value.includedPos.every((pos) => typeof pos === "string");

const isWord = (value: unknown): value is { readonly word: string } =>
  isObject(value) && typeof value.word === "string";

const isEntry = (value: unknown): value is Entry =>
  isObject(value) &&
  typeof value.surface === "string" &&
  typeof value.reading === "string" &&
  typeof value.normalizedForm === "string" &&
  isKeyOf(POS_LABELS, value.pos);

const isRun = (value: unknown): value is Run =>
  isObject(value) &&
  isKeyOf(REASON_LABELS, value.reason) &&
  isKeyOf(STATUS_LABELS, value.status) &&
  typeof value.requestedAt === "string" &&
  !Number.isNaN(Date.parse(value.requestedAt)) &&
  // Only this scheme: the page makes a link of it.
  (value.url === null ||
    (typeof value.url === "string" && value.url.startsWith("https://")));

const unexpected = (): Error => new Error("unexpected response of the API");

const readList = <T>(
  body: unknown,
  name: string,
  isItem: (value: unknown) => value is T,
): readonly T[] => {
  const list = isObject(body) ? body[name] : undefined;
  if (!Array.isArray(list) || !list.every(isItem)) {
    throw unexpected();
  }
  return list;
};

export const readSettings = (body: unknown): Settings => {
  if (!isSettings(body)) {
    throw unexpected();
  }
  return body;
};

export const readWords = (body: unknown): readonly string[] =>
  readList(body, "words", isWord).map(({ word }) => word);

export const readEntries = (body: unknown): readonly Entry[] =>
  readList(body, "entries", isEntry);

export const readRuns = (body: unknown): readonly Run[] =>
  readList(body, "runs", isRun);
