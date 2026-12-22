// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import { button, click, fakeApi, renderPage } from "./support/page";

const download = () => button("PNG をダウンロード");
const status = () => screen.getByRole("status").textContent;

describe("saving the image", () => {
  test("cannot be done while the cloud is being drawn, which is told", async () => {
    const { savePng } = await renderPage();

    expect(download().disabled).toBe(true);
    expect(status()).toBe("描画中");
    await click(download());
    expect(savePng).not.toHaveBeenCalled();
  });

  test("can be done once the cloud is drawn", async () => {
    const { renderer } = await renderPage();

    renderer.finish();

    expect(download().disabled).toBe(false);
    expect(status()).toBe("");
  });

  test("saves the displayed canvas under the unit and the word count", async () => {
    const { renderer, savePng } = await renderPage();
    renderer.finish();

    await click(download());

    expect(savePng).toHaveBeenCalledTimes(1);
    expect(savePng).toHaveBeenCalledWith(
      screen.getByRole("img"),
      "wordcloud-all-all-100.png",
    );
  });

  test.each([
    ["is being read", () => new Promise<never>(() => undefined)],
    ["could not be read", () => Promise.reject(new Error("500"))],
  ])(
    "cannot save the drawn picture while the next unit %s",
    async (_how, answer) => {
      const api = fakeApi();
      const { renderer, savePng } = await renderPage({ api });
      renderer.finish();
      api.fetchUnit.mockImplementationOnce(answer);

      await click(screen.getByRole("tab", { name: "媒体" }));

      // It would be saved under the name of the unit just chosen.
      expect(download().disabled).toBe(true);
      expect(screen.queryByRole("img")).toBeNull();
      await click(download());
      expect(savePng).not.toHaveBeenCalled();
    },
  );

  test("cannot be done while the unit is being read", async () => {
    const api = fakeApi();
    api.fetchUnit.mockReturnValue(new Promise(() => undefined));

    await renderPage({ api });

    expect(download().disabled).toBe(true);
  });
});
