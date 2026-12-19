import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { HarnessPool, RUN_URL } from "./support/harness";
import type { Harness } from "./support/harness";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

/** 3:00 JST: no daily run is due, so `claim` depends only on what a test queues. */
const BEFORE_DAILY_RUN = "2026-03-10T18:00:00Z";
/** 7:00 JST of the next day. */
const AFTER_DAILY_RUN = "2026-03-10T22:00:00Z";

const pool = new HarnessPool();
let api: Harness;

beforeEach(async () => {
  api = await pool.start(BEFORE_DAILY_RUN);
});

afterAll(async () => {
  await pool.dispose();
});

async function sendClaim(body: string | undefined) {
  return api.send("POST", "/api/internal/analysis-runs/claim", {
    authorization: `Bearer ${await api.token()}`,
    ...(body === undefined ? {} : { body }),
  });
}

describe("POST /api/internal/analysis-runs/claim", () => {
  it("answers 204 with an empty body when there is nothing to analyze", async () => {
    const reply = await api.claim();

    expect(reply.status).toBe(204);
    expect(reply.body).toBeUndefined();
  });

  it("hands over the smallest id of the requests as the runId, and each reason once", async () => {
    await api.addRun("manual", "2026-03-10T10:00:00Z", "success");
    const first = await api.addRun("settings");
    await api.addRun("settings");
    await api.addRun("manual");

    const reply = await api.claim();

    expect(reply.status).toBe(200);
    expect(reply.body).toEqual({
      runId: first,
      reasons: ["settings", "manual"],
    });
    expect(
      await api.rows("SELECT id, run_id FROM analysis_runs ORDER BY id"),
    ).toEqual([
      { id: 1, run_id: 1 },
      { id: 2, run_id: first },
      { id: 3, run_id: first },
      { id: 4, run_id: first },
    ]);
  });

  it("records the URL of the GitHub run and the time it started", async () => {
    await api.addRun("manual");
    await api.claim(
      "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/777",
    );

    expect(
      await api.rows("SELECT github_run_url, started_at FROM analysis_runs"),
    ).toEqual([
      {
        github_run_url:
          "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/777",
        started_at: "2026-03-10T18:00:00.000Z",
      },
    ]);
  });

  it("answers 400 and changes nothing for a body that does not name a GitHub run URL", async () => {
    await api.addRun("manual");

    for (const body of [
      undefined,
      "not json",
      "{}",
      JSON.stringify({ githubRunUrl: 12 }),
      JSON.stringify({ githubRunUrl: "http://github.com/runs/1" }),
    ]) {
      const reply = await sendClaim(body);
      expect(reply.status).toBe(400);
      expect(reply.body).toMatchObject({
        error: { code: "validation_failed" },
      });
    }
    expect(await api.rows("SELECT status FROM analysis_runs")).toEqual([
      { status: "queued" },
    ]);
  });

  it("hands over the daily run together with the requests that are queued", async () => {
    api.setTime(AFTER_DAILY_RUN);
    await api.addRun("settings");

    const { runId, reasons } = await api.claimRun();

    expect(new Set(reasons)).toEqual(new Set(["schedule", "settings"]));
    expect(
      (await api.rows("SELECT status FROM analysis_runs")).map((r) => r.status),
    ).toEqual(["in_progress", "in_progress"]);
    // The daily run was made by this claim, so it must not come again after the run.
    await api.finish(runId, "success");
    expect((await api.claim()).status).toBe(204);
  });

  it("does not make the daily run again when the one of today failed", async () => {
    api.setTime(AFTER_DAILY_RUN);
    const failed = await api.addRun(
      "schedule",
      "2026-03-10T21:05:00Z",
      "failure",
    );

    expect((await api.claim()).status).toBe(204);
    expect(await api.statusOf(failed)).toBe("failure");
    expect(await api.rows("SELECT id FROM analysis_runs")).toHaveLength(1);
  });

  it("makes the daily run only when no analysis is in progress", async () => {
    api.setTime(AFTER_DAILY_RUN);
    await api.addRun("manual", "2026-03-10T21:55:00Z", "in_progress");

    expect((await api.claim()).status).toBe(204);
    expect(await api.rows("SELECT reason FROM analysis_runs")).toEqual([
      { reason: "manual" },
    ]);
  });

  describe("when an analysis is in progress", () => {
    it("keeps it at exactly 30 minutes", async () => {
      const running = await api.addRun(
        "manual",
        BEFORE_DAILY_RUN,
        "in_progress",
      );
      api.advanceMinutes(30);

      expect((await api.claim()).status).toBe(204);
      expect(await api.statusOf(running)).toBe("in_progress");
    });

    it("fails it after more than 30 minutes, and answers 204 when nothing else is due", async () => {
      const running = await api.addRun(
        "manual",
        BEFORE_DAILY_RUN,
        "in_progress",
      );
      api.advanceMinutes(31);

      expect((await api.claim()).status).toBe(204);
      expect(await api.statusOf(running)).toBe("failure");
      expect(await api.rows("SELECT finished_at FROM analysis_runs")).toEqual([
        { finished_at: "2026-03-10T18:31:00.000Z" },
      ]);
    });

    it("measures the 30 minutes from when it started, not from when it was requested", async () => {
      const running = await api.addRun(
        "manual",
        "2026-03-10T16:00:00Z",
        "in_progress",
        "2026-03-10T17:50:00Z",
      );

      expect((await api.claim()).status).toBe(204);
      expect(await api.statusOf(running)).toBe("in_progress");
    });

    it("makes the daily run after failing the lost one, when today's is not made yet", async () => {
      api.setTime(AFTER_DAILY_RUN);
      const running = await api.addRun(
        "manual",
        "2026-03-10T21:00:00Z",
        "in_progress",
      );

      const { reasons } = await api.claimRun();

      expect(reasons).toEqual(["schedule"]);
      expect(await api.statusOf(running)).toBe("failure");
    });

    it("does not let a second claim take the requests that came during the run", async () => {
      await api.addRun("manual");
      await api.claimRun();
      await api.addRun("settings");

      expect((await api.claim()).status).toBe(204);
      expect(await api.statusOf(2)).toBe("queued");
    });
  });

  it("hands a run to only one of the claims that arrive together", async () => {
    await api.addRun("manual");

    const replies = await Promise.all(
      Array.from({ length: 5 }, () => api.claim(RUN_URL)),
    );

    expect(replies.map((reply) => reply.status).toSorted()).toEqual([
      200, 204, 204, 204, 204,
    ]);
  });
});

describe("POST /api/internal/analysis-runs/:runId/finish", () => {
  async function sendFinish(runId: string, body: unknown) {
    return api.internal(
      "POST",
      `/analysis-runs/${runId}/finish`,
      body === undefined ? undefined : body,
    );
  }

  it("ends only the requests of that run, and records when", async () => {
    await api.addRun("manual");
    const { runId } = await api.claimRun();
    const waiting = await api.addRun("settings");
    api.advanceMinutes(5);

    const reply = await api.finish(runId, "success");

    expect(reply.status).toBe(204);
    expect(reply.body).toBeUndefined();
    expect(await api.statusOf(waiting)).toBe("queued");
    expect(
      await api.rows(
        "SELECT finished_at FROM analysis_runs WHERE id = ?",
        runId,
      ),
    ).toEqual([{ finished_at: "2026-03-10T18:05:00.000Z" }]);
  });

  it.each(["999", "0", "-1", "abc", "1.5"])(
    "answers 409 conflict for the run %s, which does not exist",
    async (runId) => {
      await api.addRun("manual");
      await api.claimRun();

      const reply = await sendFinish(runId, { status: "success" });

      expect(reply.status).toBe(409);
      expect(reply.body).toMatchObject({ error: { code: "conflict" } });
      expect(await api.statusOf(1)).toBe("in_progress");
    },
  );

  it("answers 409 for a run that was already failed after 30 minutes", async () => {
    await api.addRun("manual");
    const { runId } = await api.claimRun();
    api.advanceMinutes(31);
    await api.claim();

    expect((await api.finish(runId, "success")).status).toBe(409);
    expect(await api.statusOf(runId)).toBe("failure");
  });

  it.each([undefined, {}, { status: "done" }, { status: "queued" }])(
    "answers 400 and changes nothing for the body %j",
    async (body) => {
      await api.addRun("manual");
      const { runId } = await api.claimRun();

      const reply = await sendFinish(String(runId), body);

      expect(reply.status).toBe(400);
      expect(reply.body).toMatchObject({
        error: { code: "validation_failed" },
      });
      expect(await api.statusOf(runId)).toBe("in_progress");
    },
  );

  it("lets only one of the finishes that arrive together win", async () => {
    await api.addRun("manual");
    const { runId } = await api.claimRun();

    const replies = await Promise.all([
      api.finish(runId, "success"),
      api.finish(runId, "failure"),
      api.finish(runId, "success"),
    ]);

    expect(replies.map((reply) => reply.status).toSorted()).toEqual([
      204, 409, 409,
    ]);
  });
});
