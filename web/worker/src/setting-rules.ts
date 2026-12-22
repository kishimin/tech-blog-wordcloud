/**
 * What the owner may register (docs/api-design.md, the admin API). The admin site checks its
 * inputs with the same functions, so this file depends on neither the Worker nor zod.
 */

/** The parts of speech of Sudachi, in the order in which they are kept and shown. */
export const PARTS_OF_SPEECH = [
  "名詞",
  "代名詞",
  "形状詞",
  "連体詞",
  "副詞",
  "接続詞",
  "感動詞",
  "動詞",
  "形容詞",
  "助動詞",
  "助詞",
  "接頭辞",
  "接尾辞",
  "記号",
  "補助記号",
  "空白",
] as const;

export type PartOfSpeech = (typeof PARTS_OF_SPEECH)[number];

const ACCOUNT = /^[A-Za-z0-9_-]{0,40}$/;
const TERM_LENGTH = 50;
// A lone surrogate cannot be written in a URL, so a term with one could not be removed.
const UNUSABLE = /[\p{Cc}\p{Cs}]/u;
const READING = /^[\u30A1-\u30FA\u30FC]{1,100}$/;

/** The form in which every text is checked, compared and kept. */
export const normalizeText = (text: string): string =>
  text.normalize("NFKC").trim();

/** An account that is not set is "". */
export const isAccount = (text: string): boolean => ACCOUNT.test(text);

export const isTerm = (text: string): boolean =>
  text !== "" && Array.from(text).length <= TERM_LENGTH && !UNUSABLE.test(text);

/** A URL drops these as parts of its path, so a term like this could not be removed. */
export const isPathStep = (text: string): boolean =>
  text === "." || text === "..";

export const isReading = (text: string): boolean => READING.test(text);
