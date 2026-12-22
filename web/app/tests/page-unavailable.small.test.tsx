// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import {
  button,
  click,
  fakeApi,
  LISTING,
  renderPage,
  wordsOf,
  QIITA,
  ALL,
} from "./support/page";

const NO_RESULTS = { analyzedAt: null, units: [] };
const field = () => screen.getByRole<HTMLInputElement>("textbox");
const tab = (name: string) =>
  screen.getByRole<HTMLButtonElement>("tab", { name });

describe("before any analysis", () => {
  test("tells it and disables every control", async () => {
    const api = fakeApi(NO_RESULTS);

    await renderPage({ api, search: "?type=source&key=qiita&limit=20" });

    expect(screen.getByText("まだ解析されていません")).toBeDefined();
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("");
    expect(
      screen
        .getAllByRole<HTMLButtonElement>("tab")
        .map((each) => each.disabled),
    ).toStrictEqual([true, true, true, true]);
    expect(field().disabled).toBe(true);
    expect(button("PNG をダウンロード").disabled).toBe(true);
    expect(screen.getByRole("banner").textContent).toBe("Tech Blog Word Cloud");
    expect(api.fetchUnit).not.toHaveBeenCalled();
  });
});

describe("when the public API cannot be read", () => {
  test("tells it and reads the list again on request", async () => {
    const api = fakeApi();
    api.fetchUnits.mockRejectedValueOnce(new Error("500"));
    await renderPage({ api });
    expect(screen.getByRole("alert").textContent).toBe("読み込めませんでした");
    expect(screen.getByRole("status").textContent).toBe("");
    expect(screen.queryByText("まだ解析されていません")).toBeNull();
    expect(tab("全記事").disabled).toBe(true);
    expect(field().disabled).toBe(true);

    await click(button("再読み込み"));

    expect(api.fetchUnits).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button", { name: "再読み込み" })).toBeNull();
    expect(field().disabled).toBe(false);
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain(
      ALL.label,
    );
  });

  test("reads the list and the chosen unit again after the unit failed", async () => {
    const api = fakeApi();
    const { renderer } = await renderPage({ api });
    api.fetchUnit.mockRejectedValueOnce(new Error("500"));
    await click(tab("媒体"));
    expect(screen.getByRole("alert").textContent).toBe("読み込めませんでした");
    expect(screen.queryByRole("img")).toBeNull();
    expect(tab("媒体").getAttribute("aria-selected")).toBe("true");
    expect(tab("年").disabled).toBe(false);

    await click(button("再読み込み"));

    expect(api.fetchUnits).toHaveBeenCalledTimes(2);
    expect(api.fetchUnits).toHaveBeenNthCalledWith(
      1,
      expect.any(AbortSignal),
      false,
    );
    // Not from the cache, which may still hold the list that led to the failure.
    expect(api.fetchUnits).toHaveBeenNthCalledWith(
      2,
      expect.any(AbortSignal),
      true,
    );
    expect(api.fetchUnit).toHaveBeenCalledTimes(3);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(renderer.latest().words).toStrictEqual(wordsOf(QIITA, 100));
  });

  test("leaves a unit that the list no longer has", async () => {
    const api = fakeApi();
    await renderPage({ api });
    api.fetchUnit.mockRejectedValueOnce(new Error("404"));
    await click(tab("媒体"));
    api.fetchUnits.mockResolvedValue({
      ...LISTING,
      units: LISTING.units.filter(({ type }) => type !== "source"),
    });

    await click(button("再読み込み"));

    expect(screen.queryByRole("alert")).toBeNull();
    expect(tab("全記事").getAttribute("aria-selected")).toBe("true");
    expect(tab("媒体").disabled).toBe(true);
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain(
      ALL.label,
    );
    expect(window.location.search).toContain("type=all");
    // The unit that is gone is not asked for again.
    expect(api.fetchUnit).toHaveBeenCalledTimes(3);
  });

  test("keeps the chosen unit and the date while the list is read again", async () => {
    const api = fakeApi();
    await renderPage({ api });
    api.fetchUnit.mockRejectedValueOnce(new Error("500"));
    await click(tab("媒体"));
    api.fetchUnits.mockReturnValue(new Promise(() => undefined));

    await click(button("再読み込み"));

    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("読み込み中");
    expect(tab("媒体").getAttribute("aria-selected")).toBe("true");
    expect(tab("年").disabled).toBe(false);
    expect(screen.getByRole("banner").textContent).toContain("2026/12/17");
  });

  test("offers to read again when the list cannot be read again", async () => {
    const api = fakeApi();
    await renderPage({ api });
    api.fetchUnit.mockRejectedValueOnce(new Error("500"));
    await click(tab("媒体"));
    api.fetchUnits.mockRejectedValueOnce(new Error("500"));

    await click(button("再読み込み"));

    expect(screen.getByRole("alert").textContent).toBe("読み込めませんでした");
    expect(tab("媒体").disabled).toBe(true);
    await click(button("再読み込み"));
    expect(screen.getByRole("img").getAttribute("aria-label")).toContain(
      QIITA.label,
    );
  });

  test.each(["list", "unit"])(
    "keeps the focus in the page after asking to read the %s again",
    async (target) => {
      const api = fakeApi();
      if (target === "list") {
        api.fetchUnits.mockRejectedValueOnce(new Error("500"));
      } else {
        api.fetchUnit.mockRejectedValueOnce(new Error("500"));
      }
      await renderPage({ api });

      await click(button("再読み込み"));

      // The button is gone, and the focus would fall back to the whole document.
      expect(document.activeElement).toBe(screen.getByRole("tabpanel"));
    },
  );

  test("tells that it is reading again while a retry is under way", async () => {
    const api = fakeApi();
    api.fetchUnits.mockRejectedValueOnce(new Error("500"));
    await renderPage({ api });
    api.fetchUnits.mockReturnValue(new Promise(() => undefined));

    await click(button("再読み込み"));

    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("読み込み中");
  });
});
