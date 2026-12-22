// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import {
  ALL,
  button,
  click,
  renderPage,
  type,
  wordsOf,
} from "./support/page";

const download = () => button("PNG をダウンロード");

describe("when the font of the cloud cannot be read", () => {
  test("tells it as a failed reading, without a picture to save", async () => {
    const { renderer, savePng } = await renderPage();

    renderer.fail();

    expect(screen.getByRole("alert").textContent).toBe("読み込めませんでした");
    expect(screen.getByRole("status").textContent).toBe("");
    expect(screen.queryByRole("img")).toBeNull();
    expect(download().disabled).toBe(true);
    await click(download());
    expect(savePng).not.toHaveBeenCalled();
  });

  test("reads the whole page again on request", async () => {
    const { api, renderer, reloadPage } = await renderPage();
    renderer.fail();

    await click(button("再読み込み"));

    // A font that failed is not requested again by the same page.
    expect(reloadPage).toHaveBeenCalledTimes(1);
    expect(api.fetchUnits).toHaveBeenCalledTimes(1);
  });

  test("tries again with other words, which may need other faces", async () => {
    const { renderer } = await renderPage();
    renderer.fail();

    await type(screen.getByRole("textbox"), "30");

    expect(screen.queryByRole("alert")).toBeNull();
    expect(renderer.latest().words).toStrictEqual(wordsOf(ALL, 30));
    renderer.finish();
    expect(download().disabled).toBe(false);
  });
});
