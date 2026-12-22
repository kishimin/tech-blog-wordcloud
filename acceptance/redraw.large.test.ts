/**
 * Acceptance test for Issue #20: redrawing 300 words when many of them share a frequency.
 *
 * The time itself (criterion 1) is not checked here: it depends on the machine, so the Issue
 * leaves it out of CI, and the pull request records it. What must hold whatever the drawing
 * does to become fast is checked for the same three distributions.
 */
import { test as base } from "@playwright/test";
import { DrawnText } from "./redraw_support";
import { expect, ViewingPage } from "./viewing_page";
import { ALL, PublicApi, QIITA } from "./viewing_page_api";
import type { Word } from "./viewing_page_api";

const test = base.extend<{
  api: PublicApi;
  view: ViewingPage;
  drawnText: DrawnText;
}>({
  api: async ({ context, baseURL }, provide) => {
    if (baseURL === undefined) {
      throw new Error("the Playwright configuration has no baseURL");
    }
    const api = new PublicApi(new URL(baseURL).origin);
    await api.install(context);
    await provide(api);
    expect(api.unexpected, "requests that must never be made").toEqual([]);
  },
  drawnText: async ({ page }, provide) => {
    await provide(await DrawnText.watch(page));
  },
  // Depends on the others, so that no page opens before they are in place.
  view: async ({ api, drawnText, page }, provide) => {
    expect(api.requests).toEqual([]);
    expect(drawnText).toBeDefined();
    await provide(new ViewingPage(page));
  },
});

test.use({ serviceWorkers: "block", actionTimeout: 15_000 });

test.beforeEach(() => {
  test.setTimeout(90_000);
});

/** The words of the unit of all articles, with other frequencies. */
function withFrequencies(
  parts: readonly (readonly [frequency: number, words: number])[],
): Word[] {
  const frequencies = parts.flatMap(([frequency, words]) =>
    Array.from({ length: words }, () => frequency),
  );
  return frequencies.map((frequency, index): Word => {
    const word = ALL.words[index];
    if (word === undefined) {
      throw new Error("the test data has too few words");
    }
    return [word[0], frequency];
  });
}

const DISTRIBUTIONS: { name: string; words: readonly Word[] }[] = [
  { name: "the frequencies of real text", words: ALL.words },
  {
    name: "a short article",
    words: withFrequencies([
      [3, 5],
      [2, 30],
      [1, 265],
    ]),
  },
  {
    name: "two frequencies",
    words: withFrequencies([
      [2, 100],
      [1, 200],
    ]),
  },
];

for (const { name, words } of DISTRIBUTIONS) {
  test.describe(name, () => {
    test("AC2: draws every word of the table inside the image after 299 becomes 300", async ({
      api,
      view,
      drawnText,
    }) => {
      api.setWords(ALL, words);
      await view.open("/?type=all&key=all&limit=299");
      const before = await view.image(ALL);

      await view.limit.fill("300");
      await view.image(ALL, { after: before });

      await view.expectTable(words);
      const drawn = await drawnText.ofLastImage();
      expect(drawn.map(({ text }) => text).toSorted()).toEqual(
        words.map(([word]) => word).toSorted(),
      );
      expect(
        drawn.filter(({ inside }) => !inside).map(({ text }) => text),
        "words that are cut off",
      ).toEqual([]);
    });

    test("AC3: gives the same PNG whatever was drawn before", async ({
      api,
      view,
    }) => {
      api.setWords(ALL, words);
      await view.open("/?type=all&key=all&limit=300");
      const first = await view.image(ALL);

      await view.limit.fill("299");
      const with299 = await view.image(ALL, { after: first });
      await view.limit.fill("300");
      const after299 = await view.image(ALL, { after: with299 });

      await view.limit.fill("7");
      const with7 = await view.image(ALL, { after: after299 });
      await view.limit.fill("300");
      const after7 = await view.image(ALL, { after: with7 });

      await view.choose(QIITA);
      const ofQiita = await view.image(QIITA, { after: after7 });
      await view.choose(ALL);
      const afterQiita = await view.image(ALL, { after: ofQiita });

      expect({ after299, after7, afterQiita }).toEqual({
        after299: first,
        after7: first,
        afterQiita: first,
      });
    });
  });
}
