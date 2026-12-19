import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { HarnessPool } from "./support/harness";
import type { Harness } from "./support/harness";

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 });

const pool = new HarnessPool();
let api: Harness;

beforeEach(async () => {
  api = await pool.start("2026-03-10T18:00:00Z");
});

afterAll(async () => {
  await pool.dispose();
});

describe("errors outside the endpoints", () => {
  it.each([
    "/",
    "/api/public/nothing",
    "/api/public/units/all",
    "/api/admin/settings",
  ])("answers 404 in the common shape for %s", async (path) => {
    const reply = await api.send("GET", path);

    expect(reply.status).toBe(404);
    expect(reply.body).toEqual({
      error: { code: "not_found", message: "not found" },
    });
    expect(reply.headers.get("Content-Type")).toBe(
      "application/json; charset=utf-8",
    );
  });

  it("answers 500 internal_error without the cause when the database fails", async () => {
    const broken = {
      DB: {
        prepare: () => {
          throw new Error("secret detail of the failure");
        },
        batch: () => {
          throw new Error("secret detail of the failure");
        },
      },
    };
    const authorization = `Bearer ${await api.token()}`;

    const reply = await api.send(
      "GET",
      "/api/internal/analysis-config",
      { authorization },
      broken,
    );

    expect(reply.status).toBe(500);
    expect(reply.body).toEqual({
      error: { code: "internal_error", message: "internal error" },
    });
  });
});
