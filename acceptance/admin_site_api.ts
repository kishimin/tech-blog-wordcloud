/**
 * Stands in for the admin API (docs/api-design.md) at the network boundary of the browser,
 * and refuses every connection to another host. It keeps what is saved, as the Worker does.
 * Every account and word is made up.
 */
import type { BrowserContext, Route } from "@playwright/test";

export interface Run {
  reason: "schedule" | "manual" | "settings";
  requestedAt: string;
  status: "queued" | "in_progress" | "success" | "failure";
  url: string | null;
}

export interface Entry {
  surface: string;
  reading: string;
  normalizedForm: string;
  pos: "proper" | "common";
}

export interface Settings {
  qiitaUserId: string;
  zennUsername: string;
  includedPos: string[];
}

export interface Change {
  method: string;
  /** Below `/api/admin`, decoded. */
  path: string;
  body: unknown;
}

export type Failure = 400 | 403 | 404 | 409 | 500 | "no connection";
export type Resource =
  "/settings" | "/excluded-words" | "/user-dictionary" | "/analysis";

export const SAVED: Settings = {
  qiitaUserId: "kakuu-user",
  zennUsername: "kakuu_writer",
  includedPos: ["名詞", "動詞", "形容詞", "形状詞"],
};

export const ENGINE: Entry = {
  surface: "架空エンジン",
  reading: "カクウエンジン",
  normalizedForm: "架空の機関",
  pos: "proper",
};

export const LANTERN: Entry = {
  surface: "灯り",
  reading: "アカリ",
  normalizedForm: "明かり",
  pos: "common",
};

const RUN_URL = "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/";

/** Newest first. None is waiting or running. */
export const FINISHED_RUNS: readonly Run[] = [
  {
    reason: "settings",
    // The next day in Japan, with seconds that must not round up.
    requestedAt: "2026-03-09T15:04:59.000Z",
    status: "success",
    url: `${RUN_URL}103`,
  },
  {
    reason: "schedule",
    requestedAt: "2026-03-08T21:00:00.000Z",
    status: "failure",
    url: `${RUN_URL}102`,
  },
  {
    reason: "manual",
    requestedAt: "2025-12-31T15:00:00.000Z",
    status: "success",
    url: null,
  },
];

const JSON_ERRORS: Record<Exclude<Failure, "no connection">, string> = {
  400: "validation_failed",
  403: "forbidden",
  404: "not_found",
  409: "conflict",
  500: "internal_error",
};

export class AdminApi {
  /** The changes that the page asked for, whether or not they were made. */
  readonly changes: Change[] = [];
  /** The requests that the page must never make. */
  readonly unexpected: string[] = [];
  settings = SAVED;
  words = ["こと", "もの"];
  entries: Entry[] = [ENGINE, LANTERN];
  runs: Run[] = [...FINISHED_RUNS];
  readonly #origin: string;
  readonly #failingReads = new Map<Resource, Failure>();
  #refusal: Failure | undefined;

  constructor(origin: string) {
    this.#origin = origin;
  }

  async install(context: BrowserContext): Promise<void> {
    await context.route("**/*", (route) => this.#answer(route));
  }

  /** Answers every change with `failure`, and makes none. */
  refuseChanges(failure: Failure): void {
    this.#refusal = failure;
  }

  failReading(resource: Resource, failure: Failure): void {
    this.#failingReads.set(resource, failure);
  }

  recover(): void {
    this.#refusal = undefined;
    this.#failingReads.clear();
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
    if (!url.pathname.startsWith("/api/")) {
      await route.continue();
      return;
    }
    const path = decodeURIComponent(url.pathname.replace("/api/admin", ""));
    if (request.method() === "GET") {
      await this.#read(route, path);
      return;
    }
    const sent = request.postData();
    const body: unknown = sent === null ? undefined : JSON.parse(sent);
    this.changes.push({ method: request.method(), path, body });
    if (this.#refusal !== undefined) {
      await answerFailure(route, this.#refusal);
      return;
    }
    await this.#change(route, request.method(), path, body);
  }

  async #read(route: Route, path: string): Promise<void> {
    const answers: Record<Resource, unknown> = {
      "/settings": this.settings,
      "/excluded-words": {
        words: this.words
          .toSorted()
          .map((word) => ({ word, createdAt: "2026-03-01T00:00:00.000Z" })),
      },
      "/user-dictionary": {
        entries: this.entries.toSorted((a, b) =>
          a.surface < b.surface ? -1 : 1,
        ),
      },
      "/analysis": { runs: this.runs.slice(0, 10) },
    };
    if (!isResource(path)) {
      this.unexpected.push(`GET ${path}`);
      await answerFailure(route, 404);
      return;
    }
    const failure = this.#failingReads.get(path);
    if (failure !== undefined) {
      await answerFailure(route, failure);
      return;
    }
    await route.fulfill({ json: answers[path] });
  }

  async #change(
    route: Route,
    method: string,
    path: string,
    body: unknown,
  ): Promise<void> {
    const [, resource = "", name] = /^(\/[^/]+)(?:\/(.+))?$/.exec(path) ?? [];
    switch (`${method} ${resource}`) {
      case "PUT /settings":
        this.settings = body as Settings;
        await this.#accept(route, 200, "settings");
        return;
      case "POST /excluded-words": {
        const { word } = body as { word: string };
        if (this.words.includes(word)) {
          await answerFailure(route, 409);
          return;
        }
        this.words = [...this.words, word];
        await this.#accept(route, 201, "settings");
        return;
      }
      case "DELETE /excluded-words":
        this.words = this.words.filter((word) => word !== name);
        await this.#accept(route, 200, "settings");
        return;
      case "POST /user-dictionary": {
        const entry = body as Entry;
        if (this.entries.some(({ surface }) => surface === entry.surface)) {
          await answerFailure(route, 409);
          return;
        }
        this.entries = [...this.entries, entry];
        await this.#accept(route, 201, "settings");
        return;
      }
      case "DELETE /user-dictionary":
        this.entries = this.entries.filter(({ surface }) => surface !== name);
        await this.#accept(route, 200, "settings");
        return;
      case "POST /analysis":
        await this.#accept(route, 202, "manual");
        return;
      default:
        this.unexpected.push(`${method} ${path}`);
        await answerFailure(route, 404);
    }
  }

  async #accept(
    route: Route,
    status: number,
    reason: "settings" | "manual",
  ): Promise<void> {
    this.runs = [
      {
        reason,
        requestedAt: "2026-03-10T03:09:00.000Z",
        status: "queued",
        url: null,
      },
      ...this.runs,
    ];
    await route.fulfill({ status, json: { analysis: { requested: true } } });
  }
}

function isResource(path: string): path is Resource {
  return [
    "/settings",
    "/excluded-words",
    "/user-dictionary",
    "/analysis",
  ].includes(path);
}

async function answerFailure(route: Route, failure: Failure): Promise<void> {
  if (failure === "no connection") {
    await route.abort("connectionrefused");
    return;
  }
  await route.fulfill({
    status: failure,
    json: {
      error: { code: JSON_ERRORS[failure], message: "made up for the test" },
    },
  });
}
