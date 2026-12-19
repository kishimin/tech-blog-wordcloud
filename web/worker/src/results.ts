import { z } from "zod";
import { sortWords } from "./words";
import type { Word } from "./words";

export const SOURCES = ["qiita", "zenn"] as const;
export type Source = (typeof SOURCES)[number];

/** docs/api-design.md: a unit holds at most 300 words. */
export const MAX_WORDS = 300;

const source = z.enum(SOURCES);
const count = z.number().int().min(0);
const utcTime = z.iso.datetime();
const word = z.tuple([z.string(), count]);

const articleSchema = z.object({
  source,
  sourceId: z.string(),
  title: z.string(),
  url: z.string().startsWith("https://"),
  publishedAt: utcTime,
});

const unitSchema = z.object({
  type: z.enum(["all", "source", "year", "article"]),
  key: z.string(),
  label: z.string(),
  stats: z.object({
    articleCount: count,
    totalTokens: count,
    distinctTokens: count,
  }),
  words: z.array(word).max(MAX_WORDS),
});

const bodySchema = z.object({
  runId: z.number().int(),
  analyzedAt: utcTime,
  failedSources: z.array(source),
  articles: z.array(articleSchema),
  units: z.array(unitSchema),
});

export interface Article {
  source: Source;
  sourceId: string;
  title: string;
  url: string;
  publishedAt: string;
}

export interface Unit {
  type: "all" | "source" | "year" | "article";
  key: string;
  label: string;
  articleCount: number;
  totalTokens: number;
  distinctTokens: number;
  words: Word[];
}

export interface Results {
  runId: number;
  analyzedAt: string;
  failedSources: Source[];
  articles: Article[];
  units: Unit[];
}

export type ParsedResults =
  { ok: true; results: Results } | { ok: false; message: string };

const ARTICLE_KEY = /^(qiita|zenn):./;
const YEAR_KEY = /^\d{4}$/;

type RawUnit = z.infer<typeof unitSchema>;

/** The source an article unit or a source unit belongs to, if its key says so. */
function sourceOf({ type, key }: RawUnit): string | undefined {
  if (type === "source") {
    return key;
  }
  return type === "article" ? key.split(":")[0] : undefined;
}

function keyFits({ type, key }: RawUnit): boolean {
  switch (type) {
    case "all":
      return key === "all";
    case "source":
      return source.safeParse(key).success;
    case "year":
      return YEAR_KEY.test(key);
    case "article":
      return ARTICLE_KEY.test(key);
  }
}

/** Dates are kept in one form, so that comparing them as text orders them in time. */
function normalized(time: string): string {
  return new Date(time).toISOString();
}

function duplicate(names: string[]): boolean {
  return new Set(names).size !== names.length;
}

/** The first rule the body breaks, or undefined when it keeps them all. */
function violation(body: z.infer<typeof bodySchema>): string | undefined {
  const failed = new Set<string>(body.failedSources);
  if (duplicate(body.articles.map((a) => `${a.source}:${a.sourceId}`))) {
    return "articles: the same article appears twice";
  }
  if (body.articles.some((a) => failed.has(a.source))) {
    return "articles: an article of a failed source";
  }
  if (duplicate(body.units.map((u) => `${u.type}/${u.key}`))) {
    return "units: the same unit appears twice";
  }
  if (!body.units.every(keyFits)) {
    return "units: a key does not fit its type";
  }
  if (body.units.some((u) => failed.has(sourceOf(u) ?? ""))) {
    return "units: a unit of a failed source";
  }
  return undefined;
}

/** Messages name the field and the rule, and never repeat a value of the body. */
function describe(error: z.ZodError): string {
  const [issue] = error.issues;
  const path = issue?.path.map(String).join(".") ?? "";
  return `${path === "" ? "body" : path}: ${issue?.code ?? "invalid"}`;
}

/** Checks a `PUT /api/internal/results` body against docs/api-design.md. */
export function parseResults(text: string): ParsedResults {
  let json: unknown;
  try {
    json = JSON.parse(text);
  } catch {
    return { ok: false, message: "body: not JSON" };
  }
  const parsed = bodySchema.safeParse(json);
  if (!parsed.success) {
    return { ok: false, message: describe(parsed.error) };
  }
  const body = parsed.data;
  const broken = violation(body);
  if (broken !== undefined) {
    return { ok: false, message: broken };
  }
  return {
    ok: true,
    results: {
      runId: body.runId,
      analyzedAt: normalized(body.analyzedAt),
      failedSources: [...new Set(body.failedSources)],
      articles: body.articles.map((a) => ({
        ...a,
        publishedAt: normalized(a.publishedAt),
      })),
      units: body.units.map(({ stats, words, ...rest }) => ({
        ...rest,
        ...stats,
        words: sortWords(words),
      })),
    },
  };
}
