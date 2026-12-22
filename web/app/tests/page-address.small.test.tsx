// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
import {
  click,
  fakeApi,
  LISTING,
  QIITA,
  renderPage,
  STATE,
  type,
  wordsOf,
  Y2025,
} from "./support/page";

const selectedTab = () =>
  screen.getByRole("tab", { selected: true }).textContent;
const field = () => screen.getByRole<HTMLInputElement>("textbox");

afterEach(() => {
  vi.restoreAllMocks();
});

describe("the address of the page", () => {
  test.each([
    ["?type=year&key=2025&limit=25", "年", Y2025, 25],
    ["?type=article&key=zenn%3Astate&limit=30", "記事", STATE, 30],
    ["?type=source&key=qiita", "媒体", QIITA, 100],
  ])("opens %s as it was shared", async (search, tab, unit, count) => {
    const { renderer } = await renderPage({ search });

    expect(selectedTab()).toBe(tab);
    expect(field().value).toBe(String(count));
    expect(renderer.latest().words).toStrictEqual(wordsOf(unit, count));
  });

  test.each([
    "",
    "?type=source&key=nowhere",
    "?type=year&key=qiita",
    "?type=unknown&key=qiita",
  ])("is rewritten to all articles for %j", async (search) => {
    await renderPage({ search });

    expect(selectedTab()).toBe("全記事");
    expect(window.location.search).toBe("?type=all&key=all&limit=100");
  });

  test("follows the unit and the count, without adding to the history", async () => {
    await renderPage();
    const length = window.history.length;
    const push = vi.spyOn(window.history, "pushState");

    await click(screen.getByRole("tab", { name: "記事" }));
    await type(field(), "20");

    expect(window.location.pathname).toBe("/");
    expect(window.location.search).toBe(
      "?type=article&key=zenn%3Astate&limit=20",
    );
    expect(window.history.length).toBe(length);
    expect(push).not.toHaveBeenCalled();
  });

  test("keeps the last valid count while the input is wrong", async () => {
    await renderPage();
    await type(field(), "40");

    await type(field(), "0");

    expect(window.location.search).toBe("?type=all&key=all&limit=40");
  });

  test("is left alone until the list of units is read", async () => {
    const api = fakeApi();
    api.fetchUnits.mockReturnValue(new Promise(() => undefined));

    await renderPage({ api, search: "?type=year&key=2025" });

    expect(window.location.search).toBe("?type=year&key=2025");
  });

  test("shows the first unit when there is none of all articles", async () => {
    await renderPage({
      api: fakeApi({
        ...LISTING,
        units: LISTING.units.filter(({ type }) => type !== "all"),
      }),
    });

    expect(selectedTab()).toBe("媒体");
    expect(window.location.search).toBe("?type=source&key=qiita&limit=100");
  });
});
