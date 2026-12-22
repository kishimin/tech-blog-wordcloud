/**
 * Stands in for the public API (docs/api-design.md) at the network boundary of the browser,
 * and refuses every connection to another host. Every article and word is made up.
 */
import type { BrowserContext, Route } from "@playwright/test";

export type Word = readonly [word: string, frequency: number];

export interface Unit {
  type: "all" | "source" | "year" | "article";
  key: string;
  label: string;
  stats: { articleCount: number; totalTokens: number; distinctTokens: number };
  words: readonly Word[];
  publishedAt?: string;
}

const FIRST_PARTS =
  "青空 朝霧 石畳 歌声 絵筆 小舟 風車 草原 粉雪 桜色 潮騒 砂丘 空色 竹林 月影 鳥籠 波音 虹色 花束 星屑".split(
    " ",
  );
const LAST_PARTS = "図 記 便 房 庭 灯 帖 暦 窓 径 話 標 駅 茶 箱".split(" ");
const COMMON_WORDS = LAST_PARTS.flatMap((last) =>
  FIRST_PARTS.map((first) => first + last),
);

/**
 * `count` words in the order of the API: by descending frequency, then by code point. The
 * frequencies fall as they do in real text, so many of the rare words share one.
 */
function wordsLedBy(heads: string, count: number): Word[] {
  return [...heads.split(" "), ...COMMON_WORDS]
    .slice(0, count)
    .map((word, index): Word => [word, Math.ceil(1500 / (index + 1) ** 1.2)])
    .toSorted(([a, countA], [b, countB]) =>
      countA === countB ? (a < b ? -1 : 1) : countB - countA,
    );
}

function article(
  key: string,
  label: string,
  publishedAt: string,
  totalTokens: number,
  heads: string,
): Unit {
  return {
    type: "article",
    key,
    label,
    publishedAt,
    stats: { articleCount: 1, totalTokens, distinctTokens: 345 },
    words: wordsLedBy(heads, 60),
  };
}

/** The unit of all articles has the most words that the API returns. */
export const ALL: Unit = {
  type: "all",
  key: "all",
  label: "全記事",
  stats: { articleCount: 1234, totalTokens: 1051234, distinctTokens: 6120 },
  words: wordsLedBy("設計 試験 配信 記録 検索 通知", 300),
};

export const QIITA: Unit = {
  type: "source",
  key: "qiita",
  label: "Qiita",
  stats: { articleCount: 1200, totalTokens: 48765, distinctTokens: 5432 },
  words: wordsLedBy("歯車 ランプ 羅針盤 灯台 望遠鏡 切符", 120),
};

/** Has fewer words than the initial word count. */
export const ZENN: Unit = {
  type: "source",
  key: "zenn",
  label: "Zenn",
  stats: { articleCount: 34, totalTokens: 2469, distinctTokens: 3 },
  words: wordsLedBy("帆船 錨 海図", 3),
};

export const YEAR_2026: Unit = {
  type: "year",
  key: "2026",
  label: "2026年",
  stats: { articleCount: 21, totalTokens: 9876, distinctTokens: 1098 },
  words: wordsLedBy("温室 種子 苗木 花壇 肥料 水路", 110),
};

export const YEAR_2025: Unit = {
  type: "year",
  key: "2025",
  label: "2025年",
  stats: { articleCount: 13, totalTokens: 8765, distinctTokens: 987 },
  words: wordsLedBy("楽譜 和音 拍子 旋律 指揮 合唱", 105),
};

export const ARTICLES = {
  reactState: article(
    "zenn:react-state-notes",
    "Reactの状態管理入門",
    "2026-01-20T00:00:00Z",
    3210,
    "状態 描画 部品 副作用 依存 更新",
  ),
  reactMap: article(
    "qiita:a1b2c3d4e5",
    "ＲＥＡＣＴで描く架空の地図",
    "2026-01-05T00:00:00Z",
    2987,
    "座標 縮尺 等高線 投影 凡例 方位",
  ),
  types: article(
    "zenn:typed-settings",
    "TypeScriptの型で守る設定",
    "2025-11-03T00:00:00Z",
    2765,
    "推論 共用体 総称 絞込 宣言 代入",
  ),
  data: article(
    "qiita:f6a7b8c9d0",
    "データ移行の手順書",
    "2025-08-14T00:00:00Z",
    2543,
    "移行 複製 索引 整合 退避 復旧",
  ),
  tests: article(
    "qiita:0a9b8c7d6e",
    "ﾃｽﾄ自動化の覚え書き",
    "2025-05-02T00:00:00Z",
    2321,
    "検証 再現 観測 境界 前提 期待",
  ),
  diary: article(
    "zenn:diary-of-nowhere",
    "架空の開発日記２０２５",
    "2025-02-10T00:00:00Z",
    2109,
    "散歩 夕焼 珈琲 本棚 雨音 昼寝",
  ),
};

/** Newest first, as the API lists them. */
export const ALL_ARTICLES: readonly Unit[] = Object.values(ARTICLES);

const UNITS: readonly Unit[] = [
  ALL,
  QIITA,
  ZENN,
  YEAR_2026,
  YEAR_2025,
  ...ALL_ARTICLES,
];

type Target = "list" | "unit";
export type Failure = "error 500" | "no connection";

const FONT = /\.(?:woff2?|ttf|otf)$/;
const UNITS_PATH = /^\/api\/public\/units(?:\/([^/]+)\/([^/]+))?$/;

export class PublicApi {
  /** The API paths requested so far. */
  readonly requests: string[] = [];
  /** The requests that the page must never make. */
  readonly unexpected: string[] = [];
  readonly #origin: string;
  #units = UNITS;
  #analyzedAt: string | null = "2026-01-31T03:00:00Z";
  readonly #failures = new Map<Target, Failure>();
  #heldFonts: Route[] | undefined;

  constructor(origin: string) {
    this.#origin = origin;
  }

  async install(context: BrowserContext): Promise<void> {
    await context.route("**/*", (route) => this.#answer(route));
  }

  setAnalyzedAt(analyzedAt: string): void {
    this.#analyzedAt = analyzedAt;
  }

  setWords(unit: Unit, words: readonly Word[]): void {
    this.#units = this.#units.map((each) =>
      each.type === unit.type && each.key === unit.key
        ? { ...each, words }
        : each,
    );
  }

  /** Answers as before the first analysis. */
  removeResults(): void {
    this.#units = [];
    this.#analyzedAt = null;
  }

  fail(target: Target, failure: Failure): void {
    this.#failures.set(target, failure);
  }

  recover(): void {
    this.#failures.clear();
  }

  /** Leaves font requests unanswered, so that drawing cannot finish. */
  holdFonts(): void {
    this.#heldFonts = [];
  }

  async releaseFonts(): Promise<void> {
    const held = this.#heldFonts ?? [];
    this.#heldFonts = undefined;
    await Promise.all(held.map((route) => route.continue()));
  }

  async #answer(route: Route): Promise<void> {
    const request = route.request();
    const url = new URL(request.url());
    if (url.protocol === "data:") {
      await route.continue();
      return;
    }
    if (url.origin !== this.#origin) {
      this.unexpected.push(`${request.method()} ${request.url()}`);
      await route.abort();
      return;
    }
    if (url.pathname.startsWith("/api/")) {
      await this.#answerApi(route, url.pathname);
      return;
    }
    const isFont = request.resourceType() === "font" || FONT.test(url.pathname);
    if (isFont && this.#heldFonts !== undefined) {
      this.#heldFonts.push(route);
      return;
    }
    await route.continue();
  }

  async #answerApi(route: Route, path: string): Promise<void> {
    this.requests.push(path);
    const match = UNITS_PATH.exec(path);
    const method = route.request().method();
    if (match === null || method !== "GET") {
      this.unexpected.push(`${method} ${path}`);
      await answerError(route, 404, "not_found");
      return;
    }
    const [, type, key] = match;
    const failure = this.#failures.get(type === undefined ? "list" : "unit");
    if (failure === "no connection") {
      await route.abort("connectionrefused");
      return;
    }
    if (failure === "error 500") {
      await answerError(route, 500, "internal_error");
      return;
    }
    if (type === undefined || key === undefined) {
      await route.fulfill({ json: this.#list() });
      return;
    }
    const unit = this.#units.find(
      (each) => each.type === type && each.key === decodeURIComponent(key),
    );
    if (unit === undefined) {
      await answerError(route, 404, "not_found");
      return;
    }
    const { label, stats, words } = unit;
    await route.fulfill({
      json: {
        type,
        key: unit.key,
        label,
        stats,
        analyzedAt: this.#analyzedAt,
        words,
      },
    });
  }

  #list() {
    return {
      analyzedAt: this.#analyzedAt,
      units: this.#units.map(({ type, key, label, stats, publishedAt }) => ({
        type,
        key,
        label,
        articleCount: stats.articleCount,
        ...(publishedAt === undefined
          ? {}
          : {
              url: `https://articles.example.com/${encodeURIComponent(key)}`,
              publishedAt,
            }),
      })),
    };
  }
}

async function answerError(
  route: Route,
  status: number,
  code: string,
): Promise<void> {
  await route.fulfill({
    status,
    json: { error: { code, message: "made up for the test" } },
  });
}
