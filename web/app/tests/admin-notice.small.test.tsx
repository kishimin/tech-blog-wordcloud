// @vitest-environment happy-dom
import { act } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import type { Run } from "../src/admin/settings";
import {
  alerts,
  DONE,
  fakeAdminApi,
  held,
  renderAdmin,
  section,
  status,
  WAITING,
} from "./support/admin-page";
import { button, click, settle } from "./support/page";

const REQUESTED = "解析を依頼しました（通常は数分で反映されます）";
const PUBLISHED = "反映されました";
const FAILED = "解析に失敗しました";

const RUNNING: Run = { ...WAITING, status: "in_progress" };
const SUCCEEDED: Run = { ...WAITING, status: "success" };
const BROKEN: Run = { ...WAITING, status: "failure" };

beforeEach(() => {
  vi.useFakeTimers({
    toFake: ["setInterval", "clearInterval", "setTimeout", "clearTimeout"],
  });
});

afterEach(() => {
  vi.useRealTimers();
});

const pass = async (ms: number) => {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
  await settle();
};

/** Presses 今すぐ更新, after which the list of the runs is `runs`. */
const requested = async (...runs: Run[]) => {
  const api = await renderAdmin();
  api.fetchRuns.mockResolvedValue(runs);
  await click(button("今すぐ更新"));
  return api;
};

describe("the notice of a request", () => {
  test("stays until the analysis has ended, and tells then that it is published", async () => {
    const api = await requested(WAITING, DONE);
    expect(status()).toBe(REQUESTED);

    api.fetchRuns.mockResolvedValue([RUNNING, DONE]);
    await pass(5_000);
    expect(status()).toBe(REQUESTED);

    api.fetchRuns.mockResolvedValue([SUCCEEDED, DONE]);
    await pass(5_000);
    expect(status()).toBe(PUBLISHED);
    expect(alerts()).toEqual([]);
  });

  test("becomes an alert when the analysis failed", async () => {
    const api = await requested(WAITING, DONE);

    api.fetchRuns.mockResolvedValue([BROKEN, DONE]);
    await pass(5_000);

    expect(alerts()).toEqual([FAILED]);
    expect(status()).toBe("");
  });

  test("tells the result of a saved setting too", async () => {
    const api = await renderAdmin();
    api.fetchRuns.mockResolvedValue([WAITING, DONE]);
    await click(section("アカウント").getByRole("button", { name: "保存" }));
    expect(status()).toBe(`保存しました。${REQUESTED}`);

    api.fetchRuns.mockResolvedValue([SUCCEEDED, DONE]);
    await pass(5_000);

    expect(status()).toBe(PUBLISHED);
  });

  test("does not take the result of an earlier run for its own", async () => {
    const api = await renderAdmin();
    const { send, accept } = held();
    api.fetchRuns.mockImplementation(async () => {
      await send();
      return [WAITING, { ...DONE, status: "failure" }];
    });

    await click(button("今すぐ更新"));
    // All that is known yet is the list from before the request.
    expect(status()).toBe(REQUESTED);
    await accept();

    expect(status()).toBe(REQUESTED);
    expect(alerts()).toEqual([]);
  });

  test("waits for the request behind a run that was already going", async () => {
    const api = await requested(WAITING, {
      ...DONE,
      status: "in_progress",
    });

    api.fetchRuns.mockResolvedValue([WAITING, DONE]);
    await pass(5_000);

    expect(status()).toBe(REQUESTED);
  });

  test("keeps the result when another run starts later", async () => {
    const api = await requested(SUCCEEDED, DONE);
    expect(status()).toBe(PUBLISHED);

    api.fetchRuns.mockResolvedValue([BROKEN, SUCCEEDED]);
    await pass(30_000);

    expect(status()).toBe(PUBLISHED);
    expect(alerts()).toEqual([]);
  });

  test("tells the result of the next request anew", async () => {
    const api = await requested(SUCCEEDED, DONE);

    api.fetchRuns.mockResolvedValue([WAITING, SUCCEEDED]);
    await click(button("今すぐ更新"));

    expect(status()).toBe(REQUESTED);
  });

  test("is not shown for a run that was not asked for here", async () => {
    const api = fakeAdminApi();
    api.fetchRuns.mockResolvedValue([RUNNING]);
    await renderAdmin(api);

    api.fetchRuns.mockResolvedValue([SUCCEEDED]);
    await pass(30_000);

    expect(status()).toBe("");
  });
});

describe("reading the runs while a result is awaited", () => {
  test("happens 5 seconds after the last answer, until the result is there", async () => {
    const api = await requested(WAITING, DONE);
    expect(api.fetchRuns).toHaveBeenCalledTimes(2);

    await pass(4_999);
    expect(api.fetchRuns).toHaveBeenCalledTimes(2);
    await pass(1);
    expect(api.fetchRuns).toHaveBeenCalledTimes(3);
    api.fetchRuns.mockResolvedValue([SUCCEEDED, DONE]);
    await pass(5_000);
    expect(api.fetchRuns).toHaveBeenCalledTimes(4);

    await pass(5_000);
    expect(api.fetchRuns).toHaveBeenCalledTimes(4);
  });

  test("does not give up an answer that takes longer", async () => {
    const api = await requested(WAITING, DONE);
    const { send, accept } = held();
    api.fetchRuns.mockImplementation(async () => {
      await send();
      return [SUCCEEDED, DONE];
    });
    await pass(5_000);
    await pass(10_000);
    expect(api.fetchRuns).toHaveBeenCalledTimes(3);

    await accept();

    expect(status()).toBe(PUBLISHED);
  });

  test("goes on after a failure to read", async () => {
    const api = await requested(WAITING, DONE);
    api.fetchRuns.mockRejectedValueOnce(new Error("500"));
    await pass(5_000);
    expect(status()).toBe(REQUESTED);

    api.fetchRuns.mockResolvedValue([SUCCEEDED, DONE]);
    await pass(5_000);

    expect(status()).toBe(PUBLISHED);
  });
});
