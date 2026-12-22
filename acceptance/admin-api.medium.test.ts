/**
 * Acceptance test for Issue #8: what the admin site changes in the Worker.
 *
 * Each `describe` is one acceptance criterion, numbered in the order of the Issue. The
 * operations and what the page shows are in admin-site.large.test.ts (docs/design.md 7.3).
 * Every account and word is made up.
 */
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { ADMIN_PAGE, AdminTestBed, AUDIENCE } from "./admin_api_support";
import type { AdminHarness, Run, TokenOptions } from "./admin_api_support";
import type { Reply } from "./worker_api_support";

// Starting the local D1 can take longer than Vitest's defaults on a busy machine.
vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

/** 3:00 JST: no daily run is due, so nothing but the admin API asks for an analysis. */
const NOW = "2026-03-10T18:00:00.000Z";
const REQUESTED = { analysis: { requested: true } };

const testBed = new AdminTestBed();
let api: AdminHarness;

beforeEach(async () => {
  api = await testBed.start(NOW);
});

afterAll(async () => {
  await testBed.stop();
});

const SETTINGS = {
  qiitaUserId: "kakuu-user_1",
  zennUsername: "kakuu_writer",
  includedPos: ["名詞", "副詞"],
};
const ENTRY = {
  surface: "架空エンジン",
  reading: "カクウエンジン",
  normalizedForm: "架空エンジン",
  pos: "proper",
};
const word = (text: string): string =>
  `/excluded-words/${encodeURIComponent(text)}`;
const surface = (text: string): string =>
  `/user-dictionary/${encodeURIComponent(text)}`;

/** One word and one entry are registered, so that every kind of change can succeed. */
async function register(): Promise<void> {
  expect(
    (await api.admin("POST", "/excluded-words", { word: "こと" })).status,
  ).toBe(201);
  expect((await api.admin("POST", "/user-dictionary", ENTRY)).status).toBe(201);
}

const CHANGES: {
  name: string;
  table: string;
  method: string;
  path: string;
  body?: unknown;
  status: number;
}[] = [
  {
    name: "saving the settings",
    table: "included_pos",
    method: "PUT",
    path: "/settings",
    body: SETTINGS,
    status: 200,
  },
  {
    name: "adding an excluded word",
    table: "excluded_words",
    method: "POST",
    path: "/excluded-words",
    body: { word: "もの" },
    status: 201,
  },
  {
    name: "removing an excluded word",
    table: "excluded_words",
    method: "DELETE",
    path: word("こと"),
    status: 200,
  },
  {
    name: "adding a dictionary entry",
    table: "user_dictionary",
    method: "POST",
    path: "/user-dictionary",
    body: { ...ENTRY, surface: "架空タービン" },
    status: 201,
  },
  {
    name: "removing a dictionary entry",
    table: "user_dictionary",
    method: "DELETE",
    path: surface(ENTRY.surface),
    status: 200,
  },
];

const ENDPOINTS: { method: string; path: string; body?: unknown }[] = [
  { method: "GET", path: "/settings" },
  { method: "GET", path: "/excluded-words" },
  { method: "GET", path: "/user-dictionary" },
  { method: "GET", path: "/analysis" },
  { method: "POST", path: "/analysis" },
  ...CHANGES,
  { method: "GET", path: "/no-such-path" },
];

describe("AC1: a request without a valid Access token", () => {
  const badTokens: { name: string; options: TokenOptions }[] = [
    { name: "signed with another key", options: { untrustedKey: true } },
    {
      name: "for another audience",
      options: { audience: ["another-audience"] },
    },
    {
      name: "of another team",
      options: { issuer: "https://another-team.cloudflareaccess.com" },
    },
    { name: "that has expired", options: { expired: true } },
    { name: "that never expires", options: { withoutExpiry: true } },
  ];

  const expectRefused = async (
    send: (method: string, path: string, body?: unknown) => Promise<Reply>,
  ): Promise<void> => {
    await register();
    const before = await api.snapshot();
    for (const { method, path, body } of ENDPOINTS) {
      const reply = await send(method, `/api/admin${path}`, body);
      expect(reply, `${method} ${path}`).toMatchObject({
        status: 403,
        body: { error: { code: "forbidden" } },
      });
    }
    expect(await api.snapshot()).toEqual(before);
  };

  it("is refused by the whole admin API when the token is missing", async () => {
    await expectRefused((method, path, body) =>
      api.send(method, path, { body }),
    );
  });

  it("is refused by the whole admin API when the token is not a JWT", async () => {
    await expectRefused((method, path, body) =>
      api.send(method, path, { token: "not-a-token", body }),
    );
  });

  it.each(badTokens)(
    "is refused by the whole admin API with a token $name",
    async ({ options }) => {
      const token = await api.token(options);
      await expectRefused((method, path, body) =>
        api.send(method, path, { token, body }),
      );
    },
  );

  it.each([
    { name: "ACCESS_TEAM_DOMAIN", value: undefined },
    { name: "ACCESS_TEAM_DOMAIN", value: "" },
    { name: "ACCESS_AUD", value: undefined },
    { name: "ACCESS_AUD", value: "" },
  ] as const)(
    "is what even a valid token makes while $name is set to $value",
    async ({ name, value }) => {
      const token = await api.token();
      await register();
      const before = await api.snapshot();
      api.setAccessSetting(name, value);
      for (const { method, path, body } of ENDPOINTS) {
        const { status } = await api.send(method, `/api/admin${path}`, {
          token,
          body,
        });
        expect(status, `${method} ${path}`).toBe(403);
      }
      expect(await api.snapshot()).toEqual(before);
    },
  );

  it("is what every request is taken for when the team's keys are not given", async () => {
    api.removeAccessKeys();
    const { status } = await api.admin("GET", "/settings");
    expect(status).toBe(403);
  });

  it("is told from one with a valid token, also among several audiences", async () => {
    const token = await api.token({ audience: ["another-audience", AUDIENCE] });
    const { status } = await api.send("GET", "/api/admin/settings", { token });
    expect(status).toBe(200);
  });

  it("does not get the admin site", async () => {
    const expired = await api.token({ expired: true });
    for (const path of ["/admin", "/admin/", "/admin/index.html"]) {
      expect((await api.send("GET", path)).status, path).toBe(403);
      expect(
        (await api.send("GET", path, { token: expired })).status,
        path,
      ).toBe(403);
    }
    expect(api.servedAssets).toEqual([]);

    const allowed = await api.send("GET", "/admin/", {
      token: await api.token(),
    });
    expect(allowed).toMatchObject({ status: 200, body: ADMIN_PAGE });
  });
});

// Not a criterion of its own: docs/design.md 6 adds it, because the browser sends the owner's
// token along with what another site asks for.
describe("AC1: a change that another site sends with a valid Access token", () => {
  it("is refused by the whole admin API", async () => {
    await register();
    const before = await api.snapshot();
    const token = await api.token();
    for (const { method, path, body } of [
      ...CHANGES,
      { method: "POST", path: "/analysis", body: undefined },
    ]) {
      const { status } = await api.send(method, `/api/admin${path}`, {
        token,
        origin: "https://another-site.example.com",
        body,
      });
      expect(status, `${method} ${path}`).toBe(403);
    }
    expect(await api.snapshot()).toEqual(before);
  });
});

describe("AC2: saving the accounts and the parts of speech", () => {
  it("starts from no account and the four initial parts of speech", async () => {
    const initial = {
      qiitaUserId: "",
      zennUsername: "",
      includedPos: ["名詞", "動詞", "形容詞", "形状詞"],
    };
    expect(await api.admin("GET", "/settings")).toMatchObject({ status: 200 });
    const { includedPos, ...accounts } = await api.analysisConfig();
    expect(accounts).toMatchObject({ qiitaUserId: "", zennUsername: "" });
    expect(new Set(includedPos as string[])).toEqual(
      new Set(initial.includedPos),
    );
  });

  it("gives the saved values to the analysis", async () => {
    expect(await api.admin("PUT", "/settings", SETTINGS)).toEqual({
      status: 200,
      body: REQUESTED,
    });

    expect(await api.analysisConfig()).toMatchObject(SETTINGS);
    expect(await api.admin("GET", "/settings")).toEqual({
      status: 200,
      body: SETTINGS,
    });
  });

  it("replaces what was saved before, and can clear an account", async () => {
    await api.admin("PUT", "/settings", SETTINGS);
    const next = {
      qiitaUserId: "",
      zennUsername: "k".repeat(40),
      includedPos: ["動詞"],
    };

    await api.admin("PUT", "/settings", next);

    expect(await api.analysisConfig()).toMatchObject(next);
  });

  it("keeps the parts of speech once each, in the order of the contract", async () => {
    await api.admin("PUT", "/settings", {
      ...SETTINGS,
      includedPos: ["空白", "動詞", "名詞", "動詞"],
    });

    expect(await api.admin("GET", "/settings")).toMatchObject({
      body: { includedPos: ["名詞", "動詞", "空白"] },
    });
  });

  it.each([
    { name: "a letter that is not allowed", change: { qiitaUserId: "架空" } },
    { name: "a slash", change: { zennUsername: "a/b" } },
    { name: "41 letters", change: { qiitaUserId: "k".repeat(41) } },
    {
      name: "an unknown part of speech",
      change: { includedPos: ["名詞", "動名詞"] },
    },
    { name: "a missing item", change: { zennUsername: undefined } },
  ])("refuses $name and changes nothing", async ({ change }) => {
    const before = await api.snapshot();
    const reply = await api.admin("PUT", "/settings", {
      ...SETTINGS,
      ...change,
    });
    expect(reply).toMatchObject({
      status: 400,
      body: { error: { code: "validation_failed" } },
    });
    expect(await api.snapshot()).toEqual(before);
  });
});

describe("AC3: the excluded words", () => {
  const words = async (): Promise<unknown> =>
    (await api.admin("GET", "/excluded-words")).body;

  it("are listed after adding and gone after removing", async () => {
    await api.admin("POST", "/excluded-words", { word: "もの" });
    await api.admin("POST", "/excluded-words", { word: "こと" });
    expect(await words()).toEqual({
      words: [
        { word: "こと", createdAt: NOW },
        { word: "もの", createdAt: NOW },
      ],
    });
    expect(await api.analysisConfig()).toMatchObject({
      excludedWords: ["こと", "もの"],
    });

    await api.admin("DELETE", word("こと"));

    expect(await words()).toMatchObject({ words: [{ word: "もの" }] });
    expect(await api.analysisConfig()).toMatchObject({
      excludedWords: ["もの"],
    });
  });

  it.each(["こと", " こと ", "　こと"])(
    "are not added twice: %j",
    async (again) => {
      await api.admin("POST", "/excluded-words", { word: "こと" });
      const before = await api.snapshot();

      const reply = await api.admin("POST", "/excluded-words", { word: again });

      expect(reply).toMatchObject({
        status: 409,
        body: { error: { code: "conflict" } },
      });
      expect(await api.snapshot()).toEqual(before);
    },
  );

  it("are normalized, but keep upper and lower case apart", async () => {
    await api.admin("POST", "/excluded-words", { word: "ＡＢＣ" });
    expect(
      (await api.admin("POST", "/excluded-words", { word: "ABC" })).status,
    ).toBe(409);
    expect(
      (await api.admin("POST", "/excluded-words", { word: "abc" })).status,
    ).toBe(201);
    expect(await api.analysisConfig()).toMatchObject({
      excludedWords: ["ABC", "abc"],
    });
  });

  it.each(["a/b", "100%", "C#", "?", "a b", "𠮷野"])(
    "can be added and removed: %j",
    async (text) => {
      expect(
        (await api.admin("POST", "/excluded-words", { word: text })).status,
      ).toBe(201);
      expect((await api.admin("DELETE", word(text))).status).toBe(200);
      expect(await words()).toEqual({ words: [] });
    },
  );

  it("may have 50 characters, counted by code points", async () => {
    expect(
      (await api.admin("POST", "/excluded-words", { word: "𠮷".repeat(50) }))
        .status,
    ).toBe(201);
  });

  it.each([
    { name: "nothing", body: { word: "" } },
    { name: "only spaces", body: { word: " 　" } },
    { name: "51 characters", body: { word: "あ".repeat(51) } },
    { name: "a line break inside", body: { word: "あ\nい" } },
    { name: "a dot", body: { word: "." } },
    { name: "two dots", body: { word: ".." } },
    { name: "a number", body: { word: 5 } },
    { name: "no word", body: {} },
    { name: "a body that is not JSON", body: "{" },
  ])("are refused when they are $name", async ({ body }) => {
    const before = await api.snapshot();
    expect(await api.admin("POST", "/excluded-words", body)).toMatchObject({
      status: 400,
    });
    expect(await api.snapshot()).toEqual(before);
  });

  it("cannot be removed when they are not registered", async () => {
    const before = await api.snapshot();
    expect(await api.admin("DELETE", word("こと"))).toMatchObject({
      status: 404,
      body: { error: { code: "not_found" } },
    });
    expect(await api.snapshot()).toEqual(before);
  });
});

describe("AC4: the user dictionary", () => {
  it("lists an entry after adding it and not after removing it", async () => {
    const other = {
      surface: "あかり",
      reading: "アカリ",
      normalizedForm: "灯り",
      pos: "common",
    };
    await api.admin("POST", "/user-dictionary", ENTRY);
    await api.admin("POST", "/user-dictionary", other);
    expect(await api.admin("GET", "/user-dictionary")).toEqual({
      status: 200,
      body: { entries: [other, ENTRY] },
    });
    expect(await api.analysisConfig()).toMatchObject({
      userDictionary: [other, ENTRY],
    });

    await api.admin("DELETE", surface(ENTRY.surface));

    expect(await api.admin("GET", "/user-dictionary")).toMatchObject({
      body: { entries: [other] },
    });
  });

  it("keeps the first entry when its surface is added again", async () => {
    await api.admin("POST", "/user-dictionary", ENTRY);
    const before = await api.snapshot();
    const again = { ...ENTRY, reading: "ベツノヨミ" };
    expect((await api.admin("POST", "/user-dictionary", again)).status).toBe(
      409,
    );
    expect(await api.snapshot()).toEqual(before);
  });

  it("takes half-width katakana as katakana", async () => {
    await api.admin("POST", "/user-dictionary", {
      ...ENTRY,
      reading: "ｶｸｳｴﾝｼﾞﾝ",
    });
    expect(await api.analysisConfig()).toMatchObject({
      userDictionary: [ENTRY],
    });
  });

  it.each([
    { name: "a reading in hiragana", change: { reading: "かくう" } },
    { name: "a reading in kanji", change: { reading: "架空" } },
    { name: "an empty reading", change: { reading: "" } },
    {
      name: "a reading of 101 characters",
      change: { reading: "ア".repeat(101) },
    },
    { name: "an empty surface", change: { surface: " " } },
    {
      name: "a surface of 51 characters",
      change: { surface: "あ".repeat(51) },
    },
    { name: "two dots as the surface", change: { surface: ".." } },
    { name: "an empty normalized form", change: { normalizedForm: "" } },
    {
      name: "a normalized form of 51 characters",
      change: { normalizedForm: "あ".repeat(51) },
    },
    { name: "an unknown part of speech", change: { pos: "verb" } },
  ])("refuses $name and changes nothing", async ({ change }) => {
    const before = await api.snapshot();
    const reply = await api.admin("POST", "/user-dictionary", {
      ...ENTRY,
      ...change,
    });
    expect(reply).toMatchObject({
      status: 400,
      body: { error: { code: "validation_failed" } },
    });
    expect(await api.snapshot()).toEqual(before);
  });

  it("may have a reading of 100 characters with the long vowel mark", async () => {
    const reading = `${"ア".repeat(99)}ー`;
    expect(
      (await api.admin("POST", "/user-dictionary", { ...ENTRY, reading }))
        .status,
    ).toBe(201);
  });

  it("cannot lose an entry that is not registered", async () => {
    expect((await api.admin("DELETE", surface("未登録"))).status).toBe(404);
    expect(await api.requests()).toEqual([]);
  });
});

describe("AC5: no part of speech", () => {
  it("is refused and changes nothing", async () => {
    const before = await api.snapshot();
    const reply = await api.admin("PUT", "/settings", {
      ...SETTINGS,
      includedPos: [],
    });
    expect(reply).toMatchObject({
      status: 400,
      body: { error: { code: "validation_failed" } },
    });
    expect(await api.snapshot()).toEqual(before);
  });
});

describe("AC6: a change that succeeds", () => {
  it.each(CHANGES)(
    "asks for one analysis: $name",
    async ({ method, path, body, status }) => {
      await register();
      const before = await api.requests();

      expect(await api.admin(method, path, body)).toEqual({
        status,
        body: REQUESTED,
      });

      expect(await api.requests()).toEqual([...before, "settings queued"]);
    },
  );

  it("is handed over to the analysis", async () => {
    await api.admin("PUT", "/settings", SETTINGS);
    const claimed = await api.internal("POST", "/analysis-runs/claim", {
      githubRunUrl:
        "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/5",
    });
    expect(claimed).toMatchObject({
      status: 200,
      body: { reasons: ["settings"] },
    });
  });
});

describe("AC7: a change that cannot be saved", () => {
  it.each(CHANGES)(
    "is not made when the analysis cannot be asked for: $name",
    async ({ method, path, body }) => {
      await register();
      await api.breakTable("analysis_runs");
      const before = await api.snapshot();

      const reply = await api.admin(method, path, body);

      expect(reply).toMatchObject({
        status: 500,
        body: { error: { code: "internal_error" } },
      });
      expect(JSON.stringify(reply.body)).not.toContain("broken for the test");
      expect(await api.snapshot()).toEqual(before);
    },
  );

  it.each(CHANGES)(
    "asks for no analysis when the change fails: $name",
    async ({ method, path, body, table }) => {
      await register();
      await api.breakTable(table);
      const before = await api.snapshot();

      expect((await api.admin(method, path, body)).status).toBe(500);

      expect(await api.snapshot()).toEqual(before);
    },
  );
});

describe("AC8: updating now", () => {
  it("asks for an analysis, also while another is waiting", async () => {
    expect(await api.admin("POST", "/analysis")).toEqual({
      status: 202,
      body: REQUESTED,
    });
    expect(await api.requests()).toEqual(["manual queued"]);
    expect(await api.admin("GET", "/analysis")).toEqual({
      status: 200,
      body: {
        runs: [
          { reason: "manual", requestedAt: NOW, status: "queued", url: null },
        ],
      },
    });

    expect((await api.admin("POST", "/analysis")).status).toBe(202);
    expect(await api.requests()).toEqual(["manual queued", "manual queued"]);
  });
});

describe("AC9: the state of the analyses", () => {
  it("has the 10 latest requests, the newest first", async () => {
    const statuses = ["queued", "in_progress", "success", "failure"];
    const reasons = ["schedule", "settings", "manual"];
    const runs = Array.from(
      { length: 12 },
      (_, index): Run => ({
        reason: reasons[index % 3] ?? "",
        requestedAt: `2026-03-${String(index + 10)}T01:00:00.000Z`,
        status: statuses[index % 4] ?? "",
        url:
          index % 2 === 0
            ? null
            : `https://github.com/kishimin/tech-blog-wordcloud/actions/runs/${String(index)}`,
      }),
    );
    // Not in the order of their times, which is not the order of their ids.
    for (const run of [...runs.slice(6), ...runs.slice(0, 6)]) {
      await api.addRun(run);
    }

    expect(await api.admin("GET", "/analysis")).toEqual({
      status: 200,
      body: { runs: runs.toReversed().slice(0, 10) },
    });
  });

  it("puts the later of two requests of one time first", async () => {
    const at = { requestedAt: NOW, status: "queued", url: null };
    await api.addRun({ ...at, reason: "manual" });
    await api.addRun({ ...at, reason: "settings" });

    expect(await api.admin("GET", "/analysis")).toMatchObject({
      body: { runs: [{ reason: "settings" }, { reason: "manual" }] },
    });
  });
});
