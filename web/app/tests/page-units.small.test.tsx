// @vitest-environment happy-dom
import { act, fireEvent, screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import type { UnitDetail } from "../src/units";
import {
  ALL,
  button,
  click,
  detailOf,
  fakeApi,
  LISTING,
  QIITA,
  renderPage,
  settle,
  type,
  wordsOf,
  Y2025,
  Y2026,
  ZENN,
} from "./support/page";

const tab = (name: string) => screen.getByRole("tab", { name });
const selectedTabs = () =>
  screen
    .getAllByRole("tab", { selected: true })
    .map((each) => each.textContent);
const select = (name: string) =>
  screen.getByRole<HTMLSelectElement>("combobox", { name });
const options = (element: HTMLSelectElement) =>
  Array.from(element.options, (option) => option.textContent);
const label = () => screen.getByRole("img").getAttribute("aria-label");

describe("the tabs of the types of unit", () => {
  test("offer the four types, with all articles selected", async () => {
    await renderPage();

    expect(
      screen.getAllByRole("tab").map((each) => each.textContent),
    ).toStrictEqual(["全記事", "媒体", "年", "記事"]);
    expect(selectedTabs()).toStrictEqual(["全記事"]);
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(
      screen.getByRole("tabpanel", { name: "全記事" }).textContent,
    ).toContain("PNG");
  });

  test.each([
    ["媒体", QIITA],
    ["年", Y2026],
  ])("show the first unit of %s", async (name, unit) => {
    const { renderer } = await renderPage();

    await click(tab(name));

    expect(selectedTabs()).toStrictEqual([name]);
    expect(renderer.latest().words).toStrictEqual(wordsOf(unit, 100));
    expect(label()).toContain(unit.label);
  });

  test("go back to all articles", async () => {
    const { renderer } = await renderPage();
    await click(tab("媒体"));

    await click(tab("全記事"));

    expect(renderer.latest().words).toStrictEqual(wordsOf(ALL, 100));
  });

  test.each([
    ["全記事", "ArrowRight", "媒体"],
    ["全記事", "ArrowLeft", "記事"],
    ["全記事", "End", "記事"],
    ["全記事", "Home", "全記事"],
    ["記事", "ArrowRight", "全記事"],
    ["年", "ArrowLeft", "媒体"],
  ])("move the choice and the focus from %s by %s", async (from, key, name) => {
    await renderPage();
    await click(tab(from));

    fireEvent.keyDown(tab(from), { key });
    await settle();

    expect(selectedTabs()).toStrictEqual([name]);
    expect(document.activeElement).toBe(tab(name));
  });

  test("leave only the chosen tab in the order of the Tab key", async () => {
    await renderPage();

    await click(tab("年"));

    expect(
      screen.getAllByRole("tab").map((each) => each.tabIndex),
    ).toStrictEqual([-1, -1, 0, -1]);
  });

  // Alt and Meta with an arrow go back and forward in the browser's history.
  test.each(["altKey", "ctrlKey", "metaKey", "shiftKey"])(
    "leave an arrow with %s to the browser",
    async (modifier) => {
      await renderPage();

      const passed = fireEvent.keyDown(tab("全記事"), {
        key: "ArrowLeft",
        [modifier]: true,
      });
      await settle();

      expect(passed).toBe(true);
      expect(selectedTabs()).toStrictEqual(["全記事"]);
    },
  );

  test("ignore other keys", async () => {
    await renderPage();

    fireEvent.keyDown(tab("全記事"), { key: "a" });
    await settle();

    expect(selectedTabs()).toStrictEqual(["全記事"]);
  });

  test("disable a type without any unit, and pass over it", async () => {
    await renderPage({
      api: fakeApi({
        ...LISTING,
        units: LISTING.units.filter(({ type }) => type !== "source"),
      }),
    });

    expect(tab("媒体")).toHaveProperty("disabled", true);
    fireEvent.keyDown(tab("全記事"), { key: "ArrowRight" });
    await settle();
    expect(selectedTabs()).toStrictEqual(["年"]);
  });
});

describe("the choice of a medium or a year", () => {
  test.each([
    ["媒体", ["Qiita", "Zenn"], ZENN],
    ["年", ["2026年", "2025年"], Y2025],
  ])(
    "lists the units of %s and shows the chosen one",
    async (name, labels, other) => {
      const { renderer, savePng } = await renderPage();
      await click(tab(name));
      expect(options(select(name))).toStrictEqual(labels);

      await type(select(name), other.key);

      expect(select(name).value).toBe(other.key);
      expect(renderer.latest().words).toStrictEqual(wordsOf(other, 100));
      renderer.finish();
      await click(button("PNG をダウンロード"));
      expect(savePng).toHaveBeenCalledWith(
        expect.any(HTMLCanvasElement),
        `wordcloud-${other.type}-${other.key}-100.png`,
      );
    },
  );
});

describe("a unit that arrives late", () => {
  test("never replaces the unit chosen after it", async () => {
    const api = fakeApi();
    const { renderer } = await renderPage({ api });
    let arrive = (detail: UnitDetail): void => {
      throw new Error(`not waiting for ${detail.label}`);
    };
    api.fetchUnit.mockImplementationOnce(
      () => new Promise((resolve) => (arrive = resolve)),
    );
    await click(tab("媒体"));
    expect(screen.getByRole("status").textContent).toBe("読み込み中");
    expect(screen.queryByRole("img")).toBeNull();
    const signal = api.fetchUnit.mock.lastCall?.[1];

    await click(tab("年"));
    await act(async () => {
      arrive(detailOf(QIITA));
      await Promise.resolve();
    });

    expect(signal?.aborted).toBe(true);
    expect(label()).toContain("2026年");
    expect(renderer.latest().words).toStrictEqual(wordsOf(Y2026, 100));
  });

  test("never replaces it by failing either", async () => {
    const api = fakeApi();
    const { renderer } = await renderPage({ api });
    let fail = (): void => {
      throw new Error("not waiting");
    };
    api.fetchUnit.mockImplementationOnce(
      () =>
        new Promise((_resolve, reject) => {
          fail = () => {
            reject(new Error("aborted"));
          };
        }),
    );
    await click(tab("媒体"));
    await click(tab("年"));

    // As `fetch` does when its request is aborted.
    await act(async () => {
      fail();
      await Promise.resolve();
    });

    expect(screen.queryByRole("alert")).toBeNull();
    expect(label()).toContain("2026年");
    expect(renderer.latest().words).toStrictEqual(wordsOf(Y2026, 100));
  });
});
