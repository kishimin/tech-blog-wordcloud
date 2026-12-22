// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import {
  ALL,
  button,
  click,
  QIITA,
  renderPage,
  type,
  wordsOf,
} from "./support/page";

const field = () =>
  screen.getByRole<HTMLInputElement>("textbox", {
    name: "単語数（1〜300）",
  });
const description = () =>
  (field().getAttribute("aria-describedby") ?? "")
    .split(" ")
    .map((id) => document.getElementById(id)?.textContent ?? "")
    .join("");
const download = () => button("PNG をダウンロード");

describe("the word count", () => {
  test("is 100 at first, in a text field for digits", async () => {
    await renderPage();

    expect(field().value).toBe("100");
    expect(field().type).toBe("text");
    expect(field().inputMode).toBe("numeric");
    expect(field().getAttribute("aria-invalid")).toBeNull();
    expect(description()).toBe("");
  });

  test("redraws as soon as it is typed, without reading the unit again", async () => {
    const { api, renderer } = await renderPage();
    renderer.finish();
    const first = renderer.latest();

    await type(field(), "３０");

    expect(field().value).toBe("３０");
    expect(renderer.latest().words).toStrictEqual(wordsOf(ALL, 30));
    expect(first.cancel).toHaveBeenCalledTimes(1);
    expect(download().disabled).toBe(true);
    expect(api.fetchUnit).toHaveBeenCalledTimes(1);
  });

  test("names the saved file after the count", async () => {
    const { renderer, savePng } = await renderPage();

    await type(field(), "300");
    renderer.finish();
    await click(download());

    expect(savePng).toHaveBeenCalledWith(
      expect.any(HTMLCanvasElement),
      "wordcloud-all-all-300.png",
    );
  });

  test("keeps the picture and tells the reason while it is wrong", async () => {
    const { renderer, savePng } = await renderPage();
    await type(field(), "40");
    renderer.finish();
    const drawings = renderer.drawings.length;

    await type(field(), "301");

    expect(field().value).toBe("301");
    expect(field().getAttribute("aria-invalid")).toBe("true");
    expect(description()).toBe("1〜300 の整数を入力してください");
    expect(renderer.drawings).toHaveLength(drawings);
    await click(download());
    expect(savePng).toHaveBeenCalledWith(
      expect.any(HTMLCanvasElement),
      "wordcloud-all-all-40.png",
    );
  });

  test("keeps the last count when the unit changes while it is wrong", async () => {
    const { renderer } = await renderPage();
    await type(field(), "40");
    await type(field(), "301");

    await click(screen.getByRole("tab", { name: "媒体" }));

    expect(renderer.latest().words).toStrictEqual(wordsOf(QIITA, 40));
    expect(window.location.search).toBe("?type=source&key=qiita&limit=40");
    expect(field().value).toBe("301");
    expect(field().getAttribute("aria-invalid")).toBe("true");
  });

  test("drops the reason once it is corrected", async () => {
    const { renderer } = await renderPage();
    await type(field(), "");

    await type(field(), "7");

    expect(field().getAttribute("aria-invalid")).toBeNull();
    expect(description()).toBe("");
    expect(renderer.latest().words).toStrictEqual(wordsOf(ALL, 7));
  });
});
