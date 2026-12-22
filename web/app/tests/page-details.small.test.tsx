// @vitest-environment happy-dom
import { fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
import {
  button,
  click,
  fakeApi,
  MAP,
  renderPage,
  settle,
  type,
  ZENN,
} from "./support/page";

const tab = (name: string) => screen.getByRole("tab", { name });
const input = () =>
  screen.getByRole<HTMLInputElement>("combobox", {
    name: "記事（題名で検索）",
  });
const noMatch = () => screen.queryByText("一致する記事がありません");
/** Whether the page kept the browser from doing what the key does by itself. */
const press = async (element: HTMLElement, key: string) => {
  const passed = fireEvent.keyDown(element, { key });
  await settle();
  return !passed;
};
const openArticles = async () => {
  await renderPage();
  await click(tab("記事"));
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("the list of articles", () => {
  test("keeps the active match in view", async () => {
    const scrolled: (string | null)[] = [];
    vi.spyOn(HTMLElement.prototype, "scrollIntoView").mockImplementation(
      function (this: HTMLElement, position) {
        expect(position).toStrictEqual({ block: "nearest" });
        scrolled.push(this.textContent);
      },
    );
    await openArticles();
    await type(input(), "react");

    await press(input(), "ArrowDown");
    await press(input(), "ArrowDown");

    expect(scrolled).toStrictEqual([
      screen.getAllByRole("option")[0]?.textContent,
      MAP.label,
    ]);
  });

  test("stays open for the keys that only type", async () => {
    await openArticles();
    await type(input(), "react");

    expect(await press(input(), "a")).toBe(false);
    expect(await press(input(), "Enter")).toBe(false);

    expect(screen.getAllByRole("option")).toHaveLength(2);
  });

  test("keeps the typed text when the field is clicked again", async () => {
    await openArticles();
    await type(input(), "react");

    await click(input());

    expect(input().value).toBe("react");
  });

  test("selects the title, so that typing replaces it", async () => {
    await openArticles();

    await click(input());

    expect(input().selectionStart).toBe(0);
    expect(input().selectionEnd).toBe(input().value.length);
    expect(input().value).not.toBe("");
  });

  test("says that nothing matches only while that is so", async () => {
    await openArticles();
    expect(noMatch()).toBeNull();

    await type(input(), "react");
    expect(noMatch()).toBeNull();

    await type(input(), "どれでもない");
    expect(noMatch()).not.toBeNull();

    await press(input(), "Escape");
    expect(noMatch()).toBeNull();
  });
});

describe("the keys of the tabs", () => {
  test("keep the page from scrolling only when they move", async () => {
    await renderPage();

    expect(await press(tab("全記事"), "a")).toBe(false);
    expect(await press(tab("全記事"), "End")).toBe(true);
  });
});

describe("the chosen tab", () => {
  test("keeps the chosen unit when it is chosen again", async () => {
    await renderPage({ search: `?type=source&key=${ZENN.key}` });

    await click(tab("媒体"));

    expect(window.location.search).toContain("key=zenn");
  });
});

describe("reading again", () => {
  test("can be asked for after every failure", async () => {
    const api = fakeApi();
    api.fetchUnits
      .mockRejectedValueOnce(new Error("500"))
      .mockRejectedValueOnce(new Error("500"));
    await renderPage({ api });

    await click(button("再読み込み"));
    await click(button("再読み込み"));

    expect(api.fetchUnits).toHaveBeenCalledTimes(3);
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
