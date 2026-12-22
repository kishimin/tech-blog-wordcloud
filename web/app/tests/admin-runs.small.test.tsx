// @vitest-environment happy-dom
import { act, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
import { AdminApiError, type FailureKind } from "../src/admin/admin-api";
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

afterEach(() => {
  vi.useRealTimers();
});

const withRuns = (...runs: Run[]) => {
  const api = fakeAdminApi();
  api.fetchRuns.mockResolvedValue(runs);
  return api;
};

const rows = () =>
  section("解析の状態")
    .getAllByRole("row")
    .slice(1)
    .map((row) => [...row.children].map(({ textContent }) => textContent));

describe("the header", () => {
  test("names the site", async () => {
    await renderAdmin();

    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "Tech Blog Word Cloud — 管理",
    );
    expect(screen.getByText("Cloudflare Access でログイン中")).toBeTruthy();
  });
});

describe("the list of the runs", () => {
  test("tells of each run when, why and how it went", async () => {
    await renderAdmin(
      withRuns(
        WAITING,
        { ...WAITING, status: "in_progress", reason: "settings" },
        DONE,
        { ...DONE, status: "failure" },
      ),
    );

    expect(rows()).toEqual([
      ["03/10 12:09", "手動", "○ 待機中", ""],
      ["03/10 12:09", "設定", "● 実行中", ""],
      ["03/10 06:00", "定期", "✓ 成功", "GitHub で見る"],
      ["03/10 06:00", "定期", "✕ 失敗", "GitHub で見る"],
    ]);
  });

  test("names its columns, and hides the marks from a screen reader", async () => {
    await renderAdmin();

    const { getAllByRole, getByText } = section("解析の状態");
    expect(
      getAllByRole("columnheader").map((cell) => cell.textContent),
    ).toEqual(["日時", "きっかけ", "状態", "実行"]);
    expect(getByText("✓").getAttribute("aria-hidden")).toBe("true");
  });

  test("links a run to GitHub", async () => {
    await renderAdmin();

    expect(section("解析の状態").getByRole("link").getAttribute("href")).toBe(
      DONE.url,
    );
  });

  test("tells when there is no run", async () => {
    await renderAdmin(withRuns());

    const { getByText, queryByRole } = section("解析の状態");
    expect(getByText("まだ解析の依頼がありません")).toBeTruthy();
    expect(queryByRole("table")).toBeNull();
  });

  test("is read again every 30 seconds, and stays while it is read", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    const api = await renderAdmin();
    api.fetchRuns.mockReturnValue(new Promise(() => undefined));

    act(() => {
      vi.advanceTimersByTime(29_999);
    });
    expect(api.fetchRuns).toHaveBeenCalledTimes(1);
    act(() => {
      vi.advanceTimersByTime(1);
    });

    expect(api.fetchRuns).toHaveBeenCalledTimes(2);
    expect(rows()).toHaveLength(1);
    expect(section("解析の状態").queryByText("読み込み中")).toBeNull();
  });

  test("is not read any more after the page went away", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    await renderAdmin();
    expect(vi.getTimerCount()).toBe(1);

    const { cleanup } = await import("@testing-library/react");
    cleanup();

    expect(vi.getTimerCount()).toBe(0);
  });
});

describe("a section that is not read yet", () => {
  test("tells that it is being read, and keeps the update for later", async () => {
    const api = fakeAdminApi();
    api.fetchRuns.mockReturnValue(new Promise(() => undefined));
    await renderAdmin(api);

    expect(section("解析の状態").getByText("読み込み中")).toBeTruthy();
    expect(button("今すぐ更新").disabled).toBe(true);
  });

  test("tells a failure, and is read again on request", async () => {
    const api = fakeAdminApi();
    api.fetchRuns.mockRejectedValueOnce(new Error("500"));
    await renderAdmin(api);
    const { getByRole, queryByText } = section("解析の状態");
    expect(getByRole("alert").textContent).toBe("読み込めませんでした");
    expect(queryByText("読み込み中")).toBeNull();
    expect(button("今すぐ更新").disabled).toBe(true);

    await click(getByRole("button", { name: "再読み込み" }));

    expect(rows()).toHaveLength(1);
    expect(alerts()).toEqual([]);
    // The button is gone, so the focus must be somewhere near.
    expect(document.activeElement).toBe(
      screen.getByRole("region", { name: "解析の状態" }),
    );
  });
});

describe("updating now", () => {
  test("asks for an analysis, tells it and reads the list again", async () => {
    const api = await renderAdmin();
    api.fetchRuns.mockResolvedValue([WAITING, DONE]);

    await click(button("今すぐ更新"));

    expect(api.requestAnalysis).toHaveBeenCalledTimes(1);
    expect(status()).toBe("解析を依頼しました（20 分以内に反映されます）");
    expect(rows()[0]?.[2]).toBe("○ 待機中");
    expect(button("今すぐ更新").disabled).toBe(true);
  });

  test.each([
    { runs: [DONE, WAITING], disabled: true },
    { runs: [{ ...DONE, status: "in_progress" as const }], disabled: true },
    { runs: [DONE, { ...DONE, status: "failure" as const }], disabled: false },
    { runs: [], disabled: false },
  ])(
    "is disabled only while a run has not ended ($disabled)",
    async ({ runs, disabled }) => {
      await renderAdmin(withRuns(...runs));

      expect(button("今すぐ更新").disabled).toBe(disabled);
    },
  );

  test("cannot be asked for twice while the request is being sent", async () => {
    const api = fakeAdminApi();
    const { send, accept } = held();
    api.requestAnalysis.mockImplementation(send);
    await renderAdmin(api);

    await click(button("今すぐ更新"));
    expect(button("今すぐ更新").disabled).toBe(true);
    expect(status()).toBe("");
    await accept();

    expect(button("今すぐ更新").disabled).toBe(false);
  });

  test.each<{ kind: FailureKind; reason: string }>([
    { kind: "invalid", reason: "入力の内容を確かめてください" },
    {
      kind: "expired",
      reason: "ログインの期限が切れました。ページを読み込み直してください",
    },
    { kind: "missing", reason: "すでに削除されています" },
    { kind: "conflict", reason: "サーバーでエラーが起きました" },
    { kind: "server", reason: "サーバーでエラーが起きました" },
    { kind: "unreachable", reason: "通信できませんでした" },
  ])("tells the reason of a failure: $kind", async ({ kind, reason }) => {
    const api = fakeAdminApi();
    api.requestAnalysis.mockRejectedValue(new AdminApiError(kind));
    await renderAdmin(api);

    await click(button("今すぐ更新"));

    expect(alerts()).toEqual([`解析を依頼できませんでした。${reason}`]);
    expect(status()).toBe("");
    expect(api.fetchRuns).toHaveBeenCalledTimes(1);
    expect(button("今すぐ更新").disabled).toBe(false);
  });

  test("tells an error that is not of the API as one of the server", async () => {
    const api = fakeAdminApi();
    api.requestAnalysis.mockRejectedValue(new Error("unknown"));
    await renderAdmin(api);

    await click(button("今すぐ更新"));

    expect(alerts()).toEqual([
      "解析を依頼できませんでした。サーバーでエラーが起きました",
    ]);
  });

  test("takes the last message away when it is asked for again", async () => {
    const api = fakeAdminApi();
    api.requestAnalysis.mockRejectedValueOnce(new AdminApiError("server"));
    const { send } = held();
    await renderAdmin(api);
    await click(button("今すぐ更新"));
    api.requestAnalysis.mockImplementation(send);

    await click(button("今すぐ更新"));
    await settle();

    expect(alerts()).toEqual([]);
  });
});
