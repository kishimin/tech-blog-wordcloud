import { describe, expect, test, vi } from "vitest";
import {
  AdminApiError,
  createAdminApi,
  type AdminApi,
  type Fetch,
} from "../src/admin/admin-api";
import type { Entry, Settings } from "../src/admin/settings";

const SETTINGS: Settings = {
  qiitaUserId: "kakuu",
  zennUsername: "",
  includedPos: ["名詞"],
};
const ENTRY: Entry = {
  surface: "架空/炉",
  reading: "カクウロ",
  normalizedForm: "架空炉",
  pos: "common",
};
const RUN = {
  reason: "settings",
  requestedAt: "2026-03-10T03:09:00.000Z",
  status: "queued",
  url: null,
};
const { signal } = new AbortController();

const answering = (response: Response) => {
  const fetch = vi.fn<Fetch>(() => Promise.resolve(response));
  return { fetch, api: createAdminApi(fetch) };
};

describe("reading", () => {
  test.each([
    {
      name: "fetchSettings",
      path: "/settings",
      body: SETTINGS,
      value: SETTINGS,
    },
    {
      name: "fetchWords",
      path: "/excluded-words",
      body: { words: [{ word: "こと", createdAt: "2026-03-01T00:00:00Z" }] },
      value: ["こと"],
    },
    {
      name: "fetchEntries",
      path: "/user-dictionary",
      body: { entries: [ENTRY] },
      value: [ENTRY],
    },
    {
      name: "fetchRuns",
      path: "/analysis",
      body: { runs: [RUN, { ...RUN, url: "https://github.com/x" }] },
      value: [RUN, { ...RUN, url: "https://github.com/x" }],
    },
  ] as const)(
    "$name gives what $path holds",
    async ({ name, path, body, value }) => {
      const { fetch, api } = answering(Response.json(body));

      expect(await api[name](signal)).toEqual(value);
      expect(fetch).toHaveBeenCalledWith(`/api/admin${path}`, {
        signal,
        cache: "no-store",
        redirect: "manual",
      });
    },
  );

  test.each([
    {
      name: "fetchSettings",
      bodies: [
        null,
        {},
        { ...SETTINGS, qiitaUserId: 1 },
        { ...SETTINGS, zennUsername: null },
        { ...SETTINGS, includedPos: "名詞" },
        { ...SETTINGS, includedPos: ["名詞", 1] },
      ],
    },
    {
      name: "fetchWords",
      bodies: [
        null,
        "x",
        {},
        { words: {} },
        { words: ["こと"] },
        { words: [{ word: 1 }] },
        { words: [null] },
        { words: [{ word: "こと" }, { word: 1 }] },
      ],
    },
    {
      name: "fetchEntries",
      bodies: [
        {},
        { entries: [null] },
        { entries: [{ ...ENTRY, surface: 1 }] },
        { entries: [{ ...ENTRY, reading: 1 }] },
        { entries: [{ ...ENTRY, normalizedForm: 1 }] },
        { entries: [{ ...ENTRY, pos: "verb" }] },
        { entries: [{ ...ENTRY, pos: "toString" }] },
      ],
    },
    {
      name: "fetchRuns",
      bodies: [
        {},
        { runs: [null] },
        { runs: [{ ...RUN, reason: "other" }] },
        { runs: [{ ...RUN, status: "lost" }] },
        { runs: [{ ...RUN, status: 1 }] },
        { runs: [{ ...RUN, requestedAt: "yesterday" }] },
        { runs: [{ ...RUN, requestedAt: 5 }] },
        { runs: [{ ...RUN, url: "javascript:alert(1)" }] },
        { runs: [{ ...RUN, url: undefined }] },
      ],
    },
  ] as const)(
    "$name fails on what does not fit the contract",
    async ({ name, bodies }) => {
      for (const body of bodies) {
        const { api } = answering(Response.json(body));
        await expect(api[name](signal), JSON.stringify(body)).rejects.toThrow(
          "unexpected response of the API",
        );
      }
    },
  );
});

describe("changing", () => {
  const changes: {
    name: string;
    change: (api: AdminApi) => Promise<void>;
    method: string;
    path: string;
    body?: unknown;
  }[] = [
    {
      name: "the settings",
      change: (api) => api.saveSettings(SETTINGS),
      method: "PUT",
      path: "/settings",
      body: SETTINGS,
    },
    {
      name: "a new word",
      change: (api) => api.addWord("こと"),
      method: "POST",
      path: "/excluded-words",
      body: { word: "こと" },
    },
    {
      name: "a word to remove",
      change: (api) => api.removeWord("a/b?c#d%"),
      method: "DELETE",
      path: "/excluded-words/a%2Fb%3Fc%23d%25",
    },
    {
      name: "a new entry",
      change: (api) => api.addEntry(ENTRY),
      method: "POST",
      path: "/user-dictionary",
      body: ENTRY,
    },
    {
      name: "an entry to remove",
      change: (api) => api.removeEntry("a/b"),
      method: "DELETE",
      path: "/user-dictionary/a%2Fb",
    },
    {
      name: "a request for analysis",
      change: (api) => api.requestAnalysis(),
      method: "POST",
      path: "/analysis",
    },
  ];

  test.each(changes)("sends $name", async ({ change, method, path, body }) => {
    const { fetch, api } = answering(
      Response.json({ analysis: { requested: true } }),
    );

    await change(api);

    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch).toHaveBeenCalledWith(`/api/admin${path}`, {
      method,
      cache: "no-store",
      redirect: "manual",
      ...(body === undefined
        ? {}
        : {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }),
    });
  });
});

describe("a failure", () => {
  const kindOf = async (api: AdminApi): Promise<unknown> => {
    try {
      await api.requestAnalysis();
    } catch (error) {
      return error instanceof AdminApiError ? error.kind : error;
    }
    return "none";
  };

  test.each([
    { status: 400, kind: "invalid" },
    { status: 403, kind: "expired" },
    { status: 404, kind: "missing" },
    { status: 409, kind: "conflict" },
    { status: 500, kind: "server" },
    { status: 401, kind: "server" },
    { status: 202, kind: "none" },
  ])("of $status is $kind", async ({ status, kind }) => {
    const { api } = answering(new Response(null, { status }));

    expect(await kindOf(api)).toBe(kind);
  });

  test("to get any answer is told apart from a bad answer", async () => {
    const api = createAdminApi(() => Promise.reject(new TypeError("offline")));

    expect(await kindOf(api)).toBe("unreachable");
  });

  test("because Access sends the browser to its login is an expired login", async () => {
    // Such a response cannot be made by hand: its status is 0.
    const redirect = new Response(null);
    Object.defineProperty(redirect, "type", { value: "opaqueredirect" });

    expect(await kindOf(answering(redirect).api)).toBe("expired");
  });

  test("says what kind it is", () => {
    expect(new AdminApiError("server").message).toBe(
      "the admin API failed: server",
    );
  });
});
