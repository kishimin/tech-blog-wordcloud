import {
  afterAll,
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import { startWaitingAnalysis } from "../src/start-analysis";
import { ACCESS_SETTINGS, HarnessPool } from "./support/harness";
import type { Harness, Reply } from "./support/harness";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

const TOKEN = "made-up-dispatch-token";
/** 3:00 JST: the daily run is not due yet. */
const NIGHT = "2026-03-10T18:00:00Z";
const SIX_IN_THE_MORNING = "2026-03-10T21:00:00Z";
const ENTRY = {
  surface: "架空語",
  reading: "カクウゴ",
  normalizedForm: "架空語",
  pos: "proper",
};

const pool = new HarnessPool();
let api: Harness;

beforeEach(async () => {
  api = await pool.start(NIGHT);
});

afterEach(() => {
  vi.restoreAllMocks();
});

afterAll(async () => {
  await pool.dispose();
});

const admin = (method: string, path: string, body?: unknown): Promise<Reply> =>
  api.admin(method, path, body, {
    DB: api.db,
    ...ACCESS_SETTINGS,
    GITHUB_DISPATCH_TOKEN: TOKEN,
  });

const look = (token: string | undefined = TOKEN): Promise<void> =>
  startWaitingAnalysis(
    { DB: api.db, GITHUB_DISPATCH_TOKEN: token },
    { now: () => api.now, send: api.sendToGitHub },
  );

describe("a change on the admin site", () => {
  it("starts the analysis workflow of main with the token", async () => {
    const reply = await admin("POST", "/analysis");

    expect(reply.status).toBe(202);
    const [request, ...others] = api.sent;
    expect(others).toEqual([]);
    expect(request?.method).toBe("POST");
    expect(request?.url).toBe(
      "https://api.github.com/repos/kishimin/tech-blog-wordcloud/actions/workflows/analyze.yml/dispatches",
    );
    expect(await request?.json()).toEqual({ ref: "main" });
    expect(Object.fromEntries(request?.headers ?? [])).toMatchObject({
      accept: "application/vnd.github+json",
      authorization: `Bearer ${TOKEN}`,
      // GitHub refuses a request without one, and Workers send none by themselves.
      "user-agent": "tech-blog-wordcloud",
      "x-github-api-version": "2026-03-10",
    });
    // The token must not follow GitHub to another address.
    expect(request?.redirect).toBe("manual");
  });

  it("starts it after every kind of change, once the request is there", async () => {
    const waiting: number[] = [];
    api.answerOfGitHub = async () => {
      waiting.push(
        (await api.rows("SELECT id FROM analysis_runs WHERE status = 'queued'"))
          .length,
      );
      return new Response(null, { status: 204 });
    };

    await admin("PUT", "/settings", {
      qiitaUserId: "kakuu-user",
      zennUsername: "",
      includedPos: ["名詞"],
    });
    await admin("POST", "/excluded-words", { word: "こと" });
    await admin("DELETE", `/excluded-words/${encodeURIComponent("こと")}`);
    await admin("POST", "/user-dictionary", ENTRY);
    await admin(
      "DELETE",
      `/user-dictionary/${encodeURIComponent(ENTRY.surface)}`,
    );

    expect(waiting).toEqual([1, 2, 3, 4, 5]);
  });

  it("does not start it for reading or for a change that is refused", async () => {
    const statuses = [
      await admin("GET", "/analysis"),
      await admin("POST", "/excluded-words", { word: "" }),
      await admin("DELETE", "/excluded-words/none"),
      await api.send(
        "POST",
        "/api/admin/analysis",
        {},
        {
          DB: api.db,
          ...ACCESS_SETTINGS,
          GITHUB_DISPATCH_TOKEN: TOKEN,
        },
      ),
    ].map(({ status }) => status);

    expect(statuses).toEqual([200, 400, 404, 403]);
    expect(api.sent).toEqual([]);
  });

  it.each([undefined, ""])(
    "is saved without asking GitHub when the token is %j",
    async (token) => {
      const reply = await api.admin("POST", "/analysis", undefined, {
        DB: api.db,
        ...ACCESS_SETTINGS,
        GITHUB_DISPATCH_TOKEN: token,
      });

      expect(reply.status).toBe(202);
      expect(api.sent).toEqual([]);
    },
  );

  it.each([
    {
      name: "refuses",
      answer: () => Promise.resolve(new Response(TOKEN, { status: 401 })),
      logged: 401,
    },
    {
      name: "sends the request elsewhere",
      answer: () => Promise.resolve(new Response(null, { status: 302 })),
      logged: 302,
    },
    {
      name: "cannot be reached",
      answer: () => Promise.reject(new TypeError(`no route for ${TOKEN}`)),
      logged: "TypeError",
    },
    {
      name: "fails with something that is no error",
      // eslint-disable-next-line @typescript-eslint/prefer-promise-reject-errors -- the case is that a caller cannot rely on an Error
      answer: () => Promise.reject(TOKEN),
      logged: "unknown",
    },
  ])(
    "stays saved and waiting when GitHub $name, and the log has no token",
    async ({ answer, logged }) => {
      const log = vi
        .spyOn(console, "error")
        .mockImplementation(() => undefined);
      api.answerOfGitHub = answer;

      const reply = await admin("POST", "/excluded-words", { word: "こと" });

      expect(reply).toMatchObject({
        status: 201,
        body: { analysis: { requested: true } },
      });
      expect(await api.statusOf(1)).toBe("queued");
      expect(log.mock.calls).toEqual([["analysis_start_failed", logged]]);
    },
  );
});

describe("the look every ten minutes", () => {
  it("starts nothing when nothing waits", async () => {
    await api.addRun("manual", "2026-03-10T10:00:00Z", "success");

    await look();

    expect(api.sent).toEqual([]);
  });

  it("starts the analysis for a request that still waits", async () => {
    await api.addRun("settings");

    await look();

    expect(api.sent).toHaveLength(1);
  });

  it("asks GitHub for nothing without a token", async () => {
    await api.addRun("settings");

    await look("");

    expect(api.sent).toEqual([]);
  });

  it("waits for the analysis in progress, unless that one is lost", async () => {
    await api.addRun("manual", api.now.toISOString(), "in_progress");
    await api.addRun("settings");

    api.advanceMinutes(30);
    await look();
    expect(api.sent).toEqual([]);

    api.advanceMinutes(1);
    await look();
    expect(api.sent).toHaveLength(1);
  });

  it("starts the daily analysis at 6:00 JST, and not again that day", async () => {
    api.setTime("2026-03-10T20:50:00Z");
    await look();
    expect(api.sent).toEqual([]);

    api.setTime(SIX_IN_THE_MORNING);
    await look();
    expect(api.sent).toHaveLength(1);

    const { runId } = await api.claimRun();
    await api.finish(runId, "failure");
    api.advanceMinutes(10);
    await look();
    expect(api.sent).toHaveLength(1);
  });
});
