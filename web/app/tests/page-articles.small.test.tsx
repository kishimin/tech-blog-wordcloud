// @vitest-environment happy-dom
import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import {
  click,
  DATA,
  MAP,
  renderPage,
  settle,
  STATE,
  type,
  wordsOf,
} from "./support/page";

const input = () =>
  screen.getByRole<HTMLInputElement>("combobox", {
    name: "記事（題名で検索）",
  });
const options = () =>
  screen.queryAllByRole("option").map((each) => each.textContent);
const option = (name: string) => screen.getByRole("option", { name });
const expanded = () => input().getAttribute("aria-expanded");
const active = () => {
  const id = input().getAttribute("aria-activedescendant");
  return id === null ? null : document.getElementById(id)?.textContent;
};
const press = async (key: string, init: KeyboardEventInit = {}) => {
  const passed = fireEvent.keyDown(input(), { key, ...init });
  await settle();
  return !passed;
};
const openArticles = async () => {
  const page = await renderPage();
  await click(screen.getByRole("tab", { name: "記事" }));
  return page;
};
const all = [STATE.label, MAP.label, DATA.label];

describe("the choice of an article", () => {
  test("starts closed, showing the newest article", async () => {
    const { renderer } = await openArticles();

    expect(input().value).toBe(STATE.label);
    expect(expanded()).toBe("false");
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(renderer.latest().words).toStrictEqual(wordsOf(STATE, 100));
  });

  test("offers every article in order when its text is emptied", async () => {
    await openArticles();

    await type(input(), "");

    expect(expanded()).toBe("true");
    expect(input().getAttribute("aria-controls")).toBe(
      screen.getByRole("listbox").id,
    );
    expect(options()).toStrictEqual(all);
    expect(active()).toBeNull();
  });

  test("opens by a click, with every article", async () => {
    await openArticles();

    await click(input());

    expect(options()).toStrictEqual(all);
  });

  test("keeps the titles that have the typed text", async () => {
    await openArticles();

    await type(input(), "react");

    expect(input().value).toBe("react");
    expect(options()).toStrictEqual([STATE.label, MAP.label]);
  });

  test("tells that no title has the text, without an empty list", async () => {
    await openArticles();

    await type(input(), "存在しない題名");

    expect(screen.queryByRole("listbox")).toBeNull();
    expect(expanded()).toBe("false");
    expect(input().getAttribute("aria-controls")).toBeNull();
    expect(screen.getByText("一致する記事がありません")).toBeDefined();
  });

  test("shows the article clicked among the matches", async () => {
    const { renderer } = await openArticles();
    await type(input(), "react");

    const kept = !fireEvent.mouseDown(option(MAP.label));
    await click(option(MAP.label));

    // The press must not move the focus, which would close the list before the click.
    expect(kept).toBe(true);
    expect(input().value).toBe(MAP.label);
    expect(expanded()).toBe("false");
    expect(renderer.latest().words).toStrictEqual(wordsOf(MAP, 100));
  });

  test("moves through the matches with the arrows, round both ends", async () => {
    await openArticles();
    await type(input(), "react");

    const seen: (string | null | undefined)[] = [];
    for (const key of [
      "ArrowDown",
      "ArrowDown",
      "ArrowDown",
      "ArrowUp",
      "ArrowUp",
    ]) {
      expect(await press(key)).toBe(true);
      seen.push(active());
    }

    expect(seen).toStrictEqual([
      STATE.label,
      MAP.label,
      STATE.label,
      MAP.label,
      STATE.label,
    ]);
    expect(option(STATE.label).getAttribute("aria-selected")).toBe("true");
    expect(option(MAP.label).getAttribute("aria-selected")).toBe("false");
  });

  test("starts from the last match with the up arrow", async () => {
    await openArticles();
    await type(input(), "");

    await press("ArrowUp");

    expect(active()).toBe(DATA.label);
  });

  test("opens with the down arrow", async () => {
    await openArticles();

    await press("ArrowDown");

    expect(options()).toStrictEqual(all);
  });

  test("chooses the active match with Enter", async () => {
    const { renderer } = await openArticles();
    await type(input(), "手順書");
    await press("ArrowDown");

    expect(await press("Enter")).toBe(true);

    expect(input().value).toBe(DATA.label);
    expect(expanded()).toBe("false");
    expect(renderer.latest().words).toStrictEqual(wordsOf(DATA, 100));
  });

  test("chooses nothing with Enter before a match is active", async () => {
    await openArticles();
    await type(input(), "手順書");

    await press("Enter");

    expect(input().value).toBe("手順書");
    expect(expanded()).toBe("true");
  });

  test("leaves the keys of an input method alone", async () => {
    await openArticles();
    await type(input(), "react");
    await press("ArrowDown");

    expect(await press("Enter", { isComposing: true })).toBe(false);

    expect(input().value).toBe("react");
  });

  test.each(["Escape", "blur"])(
    "closes by %s and shows the title again",
    async (how) => {
      await openArticles();
      await type(input(), "react");

      if (how === "blur") {
        fireEvent.blur(input());
      } else {
        await press(how);
      }

      expect(expanded()).toBe("false");
      expect(input().value).toBe(STATE.label);
    },
  );

  test("forgets the active match when the text changes", async () => {
    await openArticles();
    await type(input(), "react");
    await press("ArrowDown");

    await type(input(), "reac");

    expect(active()).toBeNull();
  });
});
