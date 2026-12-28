// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import {
  ALL,
  button,
  detailOf,
  fakeApi,
  renderPage,
  wordsOf,
} from "./support/page";

const canvas = () => screen.getByRole<HTMLCanvasElement>("img");

describe("opening the viewing page", () => {
  test("draws the 100 most frequent words of all articles", async () => {
    const { api, renderer } = await renderPage();

    expect(api.fetchUnit).toHaveBeenCalledTimes(1);
    expect(renderer.latest().words).toStrictEqual(wordsOf(ALL, 100));
    expect(renderer.latest().canvas).toBe(canvas());
    expect([canvas().width, canvas().height]).toStrictEqual([1280, 720]);
  });

  test("describes the picture by the unit and its top words", async () => {
    await renderPage();

    expect(canvas().getAttribute("aria-label")).toMatch(/全記事.*all-0.*all-4/);
    expect(canvas().getAttribute("aria-label")).not.toContain("all-5");
  });

  test("describes the unit by its top words, even when fewer are drawn", async () => {
    await renderPage({ search: "?limit=2" });

    expect(canvas().getAttribute("aria-label")).toContain("all-4");
  });

  test("shows the statistics with digits grouped", async () => {
    await renderPage();

    const statistics = screen.getByRole("group", { name: "統計" });
    expect(statistics.textContent).toBe(
      "記事数1,234延べ語数51,234異なり語数6,120",
    );
  });

  test("shows the last analysis in Japan time", async () => {
    await renderPage();

    expect(screen.getByRole("banner").textContent).toBe(
      "ブログモ最終解析 2026/12/17 06:03",
    );
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "ブログモ",
    );
  });

  test("offers the contact form and the privacy policy", async () => {
    await renderPage();

    expect(
      screen.getByRole("link", { name: "お問い合わせ" }).getAttribute("href"),
    ).toBe(
      "https://docs.google.com/forms/d/e/1FAIpQLSfaUM5kkUBPSXUQyr6fJBFEQXAtLbQFQfGyRqPDGhfSDuvN8Q/viewform",
    );
    expect(
      screen
        .getByRole("link", { name: "プライバシーポリシー" })
        .getAttribute("href"),
    ).toBe("/privacy/");
  });

  test("tells that it is reading until the unit arrives", async () => {
    const api = fakeApi();
    api.fetchUnit.mockReturnValue(new Promise(() => undefined));

    await renderPage({ api });

    expect(screen.getByRole("status").textContent).toBe("読み込み中");
    expect(screen.queryByRole("img")).toBeNull();
  });

  test("shows and offers to save the picture of a unit without a word", async () => {
    const api = fakeApi();
    api.fetchUnit.mockResolvedValue(detailOf(ALL, 0));
    const { renderer } = await renderPage({ api });

    renderer.finish();

    expect(screen.getByRole("img").getAttribute("aria-label")).toBe(ALL.label);
    expect(button("PNG をダウンロード").disabled).toBe(false);
    expect(screen.getByRole("status").textContent).toBe("");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("group", { name: "統計" }).textContent).toContain(
      "記事数1,234",
    );
  });
});
