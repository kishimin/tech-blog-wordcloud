import {
  readEntries,
  readRuns,
  readSettings,
  readWords,
} from "./admin-api-shape";
import type { Entry, Run, Settings } from "./settings";

export type Fetch = (url: string, init: RequestInit) => Promise<Response>;

export type FailureKind =
  "invalid" | "expired" | "missing" | "conflict" | "server" | "unreachable";

/** Why the admin API did not do what it was asked for. */
export class AdminApiError extends Error {
  readonly kind: FailureKind;

  constructor(kind: FailureKind) {
    super(`the admin API failed: ${kind}`);
    this.kind = kind;
  }
}

export interface AdminApi {
  readonly fetchSettings: (signal: AbortSignal) => Promise<Settings>;
  readonly fetchWords: (signal: AbortSignal) => Promise<readonly string[]>;
  readonly fetchEntries: (signal: AbortSignal) => Promise<readonly Entry[]>;
  readonly fetchRuns: (signal: AbortSignal) => Promise<readonly Run[]>;
  readonly saveSettings: (settings: Settings) => Promise<void>;
  readonly addWord: (word: string) => Promise<void>;
  readonly removeWord: (word: string) => Promise<void>;
  readonly addEntry: (entry: Entry) => Promise<void>;
  readonly removeEntry: (surface: string) => Promise<void>;
  readonly requestAnalysis: () => Promise<void>;
}

const KINDS: ReadonlyMap<number, FailureKind> = new Map([
  [400, "invalid"],
  [403, "expired"],
  [404, "missing"],
  [409, "conflict"],
]);

export const createAdminApi = (fetch: Fetch): AdminApi => {
  const send = async (path: string, init: RequestInit): Promise<Response> => {
    let response: Response;
    try {
      response = await fetch(`/api/admin${path}`, {
        ...init,
        cache: "no-store",
        // Access answers an expired login with its page on another site, which cannot be read.
        redirect: "manual",
      });
    } catch {
      throw new AdminApiError("unreachable");
    }
    if (response.type === "opaqueredirect") {
      throw new AdminApiError("expired");
    }
    if (!response.ok) {
      throw new AdminApiError(KINDS.get(response.status) ?? "server");
    }
    return response;
  };
  const read = async (path: string, signal: AbortSignal): Promise<unknown> =>
    (await send(path, { signal })).json();
  const change = async (
    method: string,
    path: string,
    body?: unknown,
  ): Promise<void> => {
    await send(path, {
      method,
      ...(body === undefined
        ? {}
        : {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }),
    });
  };
  return {
    fetchSettings: async (signal) =>
      readSettings(await read("/settings", signal)),
    fetchWords: async (signal) =>
      readWords(await read("/excluded-words", signal)),
    fetchEntries: async (signal) =>
      readEntries(await read("/user-dictionary", signal)),
    fetchRuns: async (signal) => readRuns(await read("/analysis", signal)),
    saveSettings: (settings) => change("PUT", "/settings", settings),
    addWord: (word) => change("POST", "/excluded-words", { word }),
    removeWord: (word) =>
      change("DELETE", `/excluded-words/${encodeURIComponent(word)}`),
    addEntry: (entry) => change("POST", "/user-dictionary", entry),
    removeEntry: (surface) =>
      change("DELETE", `/user-dictionary/${encodeURIComponent(surface)}`),
    requestAnalysis: () => change("POST", "/analysis"),
  };
};
