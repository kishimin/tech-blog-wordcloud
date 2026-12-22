import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { ACCESS_SETTINGS, HarnessPool } from "./support/harness";
import type { Harness, Reply } from "./support/harness";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

const NOW = "2026-03-10T18:00:00.000Z";
const LATER = "2026-03-10T18:10:00.000Z";
const REQUESTED = { analysis: { requested: true } };
const pool = new HarnessPool();
let api: Harness;

beforeEach(async () => {
  api = await pool.start(NOW);
});

afterAll(async () => {
  await pool.dispose();
});

const SETTINGS = {
  qiitaUserId: "kakuu-user",
  zennUsername: "kakuu_writer",
  includedPos: ["名詞", "副詞"],
};
const ENTRY = {
  surface: "架空エンジン",
  reading: "カクウエンジン",
  normalizedForm: "架空の機関",
  pos: "proper",
};

const requests = () =>
  api.rows(
    "SELECT reason, status, requested_at FROM analysis_runs ORDER BY id",
  );
const settingsRequest = (at: string) => ({
  reason: "settings",
  status: "queued",
  requested_at: at,
});

function expectError(
  reply: Reply,
  status: number,
  code: string,
  message: string,
) {
  expect(reply.status).toBe(status);
  expect(reply.body).toEqual({ error: { code, message } });
}

describe("the settings", () => {
  it("are given in the order of the contract, not in that of the migration", async () => {
    expect(
      await api.rows("SELECT pos FROM included_pos ORDER BY rowid"),
    ).toEqual(["名詞", "動詞", "形容詞", "形状詞"].map((pos) => ({ pos })));
    expect((await api.admin("GET", "/settings")).body).toEqual({
      qiitaUserId: "",
      zennUsername: "",
      includedPos: ["名詞", "形状詞", "動詞", "形容詞"],
    });
  });

  it("are replaced as a whole, with a request for analysis", async () => {
    api.setTime(LATER);

    const reply = await api.admin("PUT", "/settings", {
      ...SETTINGS,
      qiitaUserId: " ｋａｋｕｕ ",
      includedPos: ["空白", "名詞", "空白"],
    });

    expect(reply).toMatchObject({ status: 200, body: REQUESTED });
    expect(await api.rows("SELECT * FROM settings")).toEqual([
      {
        id: 1,
        qiita_user_id: "kakuu",
        zenn_username: "kakuu_writer",
        updated_at: LATER,
      },
    ]);
    expect(
      await api.rows("SELECT pos FROM included_pos ORDER BY rowid"),
    ).toEqual([{ pos: "名詞" }, { pos: "空白" }]);
    expect(await requests()).toEqual([settingsRequest(LATER)]);
  });

  it.each([{ qiitaUserId: "a b" }, { zennUsername: "架空" }])(
    "are refused with the reason for %j",
    async (change) => {
      const reply = await api.admin("PUT", "/settings", {
        ...SETTINGS,
        ...change,
      });

      expect(reply.status).toBe(400);
      expect(JSON.stringify(reply.body)).toContain(
        "must be up to 40 letters of A-Z a-z 0-9 _ -",
      );
      expect(await requests()).toEqual([]);
    },
  );

  it("are refused without a part of speech", async () => {
    const reply = await api.admin("PUT", "/settings", {
      ...SETTINGS,
      includedPos: [],
    });

    expect(reply.status).toBe(400);
    expect(await requests()).toEqual([]);
  });
});

describe("the excluded words", () => {
  it("are listed by word with the time they were added", async () => {
    await api.admin("POST", "/excluded-words", { word: "もの" });
    api.setTime(LATER);
    const reply = await api.admin("POST", "/excluded-words", { word: "こと" });

    expect(reply).toMatchObject({ status: 201, body: REQUESTED });
    expect((await api.admin("GET", "/excluded-words")).body).toEqual({
      words: [
        { word: "こと", createdAt: LATER },
        { word: "もの", createdAt: NOW },
      ],
    });
    expect(await requests()).toEqual([
      settingsRequest(NOW),
      settingsRequest(LATER),
    ]);
  });

  it("are kept as they are when one is added again", async () => {
    await api.admin("POST", "/excluded-words", { word: "こと" });
    api.setTime(LATER);

    const reply = await api.admin("POST", "/excluded-words", { word: "こと" });

    expectError(reply, 409, "conflict", "already registered");
    expect(await api.rows("SELECT * FROM excluded_words")).toEqual([
      { word: "こと", created_at: NOW },
    ]);
    expect(await requests()).toHaveLength(1);
  });

  it("lose only the removed word", async () => {
    await api.admin("POST", "/excluded-words", { word: "a/b" });
    await api.admin("POST", "/excluded-words", { word: "a" });

    const reply = await api.admin("DELETE", "/excluded-words/a%2Fb");

    expect(reply).toMatchObject({ status: 200, body: REQUESTED });
    expect(await api.rows("SELECT word FROM excluded_words")).toEqual([
      { word: "a" },
    ]);
    expect(await requests()).toHaveLength(3);
  });

  it("lose a word only by the exact form it is kept in", async () => {
    await api.admin("POST", "/excluded-words", { word: "ABC" });

    for (const other of ["abc", "ＡＢＣ", " ABC"]) {
      const path = `/excluded-words/${encodeURIComponent(other)}`;
      expect((await api.admin("DELETE", path)).status, other).toBe(404);
    }

    expect(await api.rows("SELECT word FROM excluded_words")).toEqual([
      { word: "ABC" },
    ]);
    expect(await requests()).toHaveLength(1);
  });

  it("are not changed by the removal of a word that is not there", async () => {
    const reply = await api.admin("DELETE", "/excluded-words/%E3%81%93");

    expectError(reply, 404, "not_found", "not found");
    expect(await requests()).toEqual([]);
  });

  it.each([
    { word: "", reason: "must be 1 to 50 characters" },
    { word: "..", reason: "must be neither . nor .." },
  ])("refuse $word with the reason", async ({ word, reason }) => {
    const reply = await api.admin("POST", "/excluded-words", { word });

    expect(reply.status).toBe(400);
    expect(JSON.stringify(reply.body)).toContain(reason);
  });
});

describe("the user dictionary", () => {
  it("keeps each entry normalized, and lists them by surface", async () => {
    const reply = await api.admin("POST", "/user-dictionary", {
      ...ENTRY,
      surface: " 架空エンジン",
      reading: "ｶｸｳｴﾝｼﾞﾝ",
      normalizedForm: "架空の機関　",
    });
    await api.admin("POST", "/user-dictionary", {
      ...ENTRY,
      surface: "Ａ",
      pos: "common",
    });

    expect(reply).toMatchObject({ status: 201, body: REQUESTED });
    expect((await api.admin("GET", "/user-dictionary")).body).toEqual({
      entries: [{ ...ENTRY, surface: "A", pos: "common" }, ENTRY],
    });
    expect(
      await api.rows("SELECT DISTINCT created_at FROM user_dictionary"),
    ).toEqual([{ created_at: NOW }]);
    expect(await requests()).toEqual([
      settingsRequest(NOW),
      settingsRequest(NOW),
    ]);
  });

  it("keeps the first of two entries with one surface", async () => {
    await api.admin("POST", "/user-dictionary", ENTRY);

    const reply = await api.admin("POST", "/user-dictionary", {
      ...ENTRY,
      reading: "ベツ",
    });

    expectError(reply, 409, "conflict", "already registered");
    expect((await api.admin("GET", "/user-dictionary")).body).toEqual({
      entries: [ENTRY],
    });
    expect(await requests()).toHaveLength(1);
  });

  it("tells surfaces apart by their case, but not by their width", async () => {
    await api.admin("POST", "/user-dictionary", { ...ENTRY, surface: "ABC" });

    const add = async (surface: string) =>
      (await api.admin("POST", "/user-dictionary", { ...ENTRY, surface }))
        .status;
    expect(await add("ＡＢＣ")).toBe(409);
    expect(await add("abc")).toBe(201);
    expect((await api.admin("DELETE", "/user-dictionary/Abc")).status).toBe(
      404,
    );
    expect(
      await api.rows("SELECT surface FROM user_dictionary ORDER BY surface"),
    ).toEqual([{ surface: "ABC" }, { surface: "abc" }]);
  });

  it("loses only the removed entry", async () => {
    await api.admin("POST", "/user-dictionary", ENTRY);
    await api.admin("POST", "/user-dictionary", { ...ENTRY, surface: "灯り" });

    const path = `/user-dictionary/${encodeURIComponent(ENTRY.surface)}`;
    expect(await api.admin("DELETE", path)).toMatchObject({
      status: 200,
      body: REQUESTED,
    });
    expectError(await api.admin("DELETE", path), 404, "not_found", "not found");

    expect(await api.rows("SELECT surface FROM user_dictionary")).toEqual([
      { surface: "灯り" },
    ]);
    expect(await requests()).toHaveLength(3);
  });

  it.each([
    { change: { surface: "." }, reason: "must be neither . nor .." },
    { change: { reading: "かな" }, reason: "must be 1 to 100 katakana" },
    { change: { normalizedForm: "" }, reason: "must be 1 to 50 characters" },
    { change: { pos: "verb" }, reason: "pos: invalid_value" },
  ])("refuses $change with the reason", async ({ change, reason }) => {
    const reply = await api.admin("POST", "/user-dictionary", {
      ...ENTRY,
      ...change,
    });

    expect(reply.status).toBe(400);
    expect(JSON.stringify(reply.body)).toContain(reason);
    expect(await requests()).toEqual([]);
  });

  it("lets the normalized form be a dot, which no URL has to name", async () => {
    const reply = await api.admin("POST", "/user-dictionary", {
      ...ENTRY,
      normalizedForm: ".",
    });

    expect(reply.status).toBe(201);
  });
});

describe("the analysis", () => {
  it("is asked for at the time of the request", async () => {
    const reply = await api.admin("POST", "/analysis");

    expect(reply).toMatchObject({ status: 202, body: REQUESTED });
    expect(await requests()).toEqual([
      { reason: "manual", status: "queued", requested_at: NOW },
    ]);
  });

  it("shows the run that took the request", async () => {
    await api.admin("POST", "/analysis");
    await api.claim(
      "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/7",
    );

    expect((await api.admin("GET", "/analysis")).body).toEqual({
      runs: [
        {
          reason: "manual",
          requestedAt: NOW,
          status: "in_progress",
          url: "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/7",
        },
      ],
    });
  });

  it("shows the 10 latest requests, the later one of one time first", async () => {
    for (let minute = 10; minute < 20; minute += 1) {
      await api.addRun("schedule", `2026-03-10T17:${String(minute)}:00.000Z`);
    }
    await api.addRun("manual", "2026-03-10T17:19:00.000Z");

    const { body } = await api.admin("GET", "/analysis");

    expect(body).toMatchObject({
      runs: [
        { reason: "manual", requestedAt: "2026-03-10T17:19:00.000Z" },
        { reason: "schedule", requestedAt: "2026-03-10T17:19:00.000Z" },
        ...[18, 17, 16, 15, 14, 13, 12, 11].map((minute) => ({
          requestedAt: `2026-03-10T17:${String(minute)}:00.000Z`,
        })),
      ],
    });
  });
});

describe("every request to the admin API", () => {
  it("needs a valid token before anything else is looked at", async () => {
    for (const path of ["", "/settings", "/no-such-path"]) {
      const reply = await api.send(
        "PUT",
        `/api/admin${path}`,
        { body: "{" },
        { DB: api.db, ...ACCESS_SETTINGS },
      );
      expect(reply.status, path).toBe(403);
      expect(reply.headers.get("Cache-Control"), path).toBe("no-store");
    }
    expect((await api.admin("GET", "/no-such-path")).status).toBe(404);
  });

  it("is answered so that no cache keeps it", async () => {
    for (const path of [
      "/settings",
      "/excluded-words",
      "/analysis",
      "/no-such-path",
    ]) {
      const { headers } = await api.admin("GET", path);
      expect(headers.get("Cache-Control"), path).toBe("no-store");
    }
  });

  it("is answered so also after a change and after each failure", async () => {
    const word = { word: "こと" };
    const failing = () => {
      throw new Error("broken for the test");
    };
    vi.spyOn(console, "error").mockImplementationOnce(() => undefined);
    const replies = [
      await api.admin("POST", "/excluded-words", word),
      await api.admin("POST", "/excluded-words", word),
      await api.admin("POST", "/excluded-words", {}),
      await api.admin("GET", "/settings", undefined, {
        DB: { prepare: failing, batch: failing },
        ...ACCESS_SETTINGS,
      }),
    ];

    expect(replies.map(({ status }) => status)).toEqual([201, 409, 400, 500]);
    for (const { headers } of replies) {
      expect(headers.get("Cache-Control")).toBe("no-store");
    }
  });

  it("reads nothing when it is refused", async () => {
    const touched = vi.fn(() => {
      throw new Error("the database must not be touched");
    });

    const { status } = await api.send(
      "GET",
      "/api/admin/settings",
      {},
      {
        DB: { prepare: touched, batch: touched },
        ...ACCESS_SETTINGS,
      },
    );

    expect(status).toBe(403);
    expect(touched).not.toHaveBeenCalled();
  });

  it("may change something only from the Worker's own pages", async () => {
    const send = async (method: string, origin: string) =>
      (
        await api.send(
          method,
          "/api/admin/analysis",
          {
            headers: {
              "Cf-Access-Jwt-Assertion": await api.accessToken(),
              Origin: origin,
            },
          },
          { DB: api.db, ...ACCESS_SETTINGS },
        )
      ).status;

    expect(await send("POST", "https://other.example.com")).toBe(403);
    expect(await send("POST", "null")).toBe(403);
    expect(await send("POST", "http://localhost:8080")).toBe(403);
    expect(await requests()).toEqual([]);
    expect(await send("GET", "https://other.example.com")).toBe(200);
    expect(await send("POST", "http://localhost")).toBe(202);
  });
});
