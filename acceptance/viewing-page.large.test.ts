/**
 * Acceptance test for Issue #7: the viewing page.
 *
 * Each `describe` is one acceptance criterion, numbered in the order of the Issue. The page is
 * the built one, in a real browser; only the public API is replaced. A change of the word
 * cloud is seen by whether the bytes of its PNG change, never by its colors or sizes.
 */
import { AxeBuilder } from "@axe-core/playwright";
import { test as base } from "@playwright/test";
import { expect, ViewingPage } from "./viewing_page";
import {
  ALL,
  ALL_ARTICLES,
  ARTICLES,
  PublicApi,
  QIITA,
  YEAR_2025,
  YEAR_2026,
  ZENN,
} from "./viewing_page_api";
import type { Failure, Unit } from "./viewing_page_api";

const test = base.extend<{ api: PublicApi; view: ViewingPage }>({
  api: async ({ context, baseURL }, provide) => {
    if (baseURL === undefined) {
      throw new Error("the Playwright configuration has no baseURL");
    }
    const api = new PublicApi(new URL(baseURL).origin);
    await api.install(context);
    await provide(api);
    expect(api.unexpected, "requests that must never be made").toEqual([]);
  },
  // Depends on `api`, so that no page opens before the API is replaced.
  view: async ({ api, page }, provide) => {
    expect(api.requests).toEqual([]);
    await provide(new ViewingPage(page));
  },
});

test.use({
  // Not Japan, and behind UTC: a time in Japan must not come from the browser's own zone.
  timezoneId: "America/Los_Angeles",
  // A service worker's requests would go around the replaced API.
  serviceWorkers: "block",
  actionTimeout: 15_000,
});

test.beforeEach(() => {
  test.setTimeout(90_000);
});

const DEFAULT_LIMIT = 100;

const TYPES: { tab: string; first: Unit; other: Unit; units: Unit[] }[] = [
  { tab: "媒体", first: QIITA, other: ZENN, units: [QIITA, ZENN] },
  {
    tab: "年",
    first: YEAR_2026,
    other: YEAR_2025,
    units: [YEAR_2026, YEAR_2025],
  },
  {
    tab: "記事",
    first: ARTICLES.reactState,
    other: ARTICLES.data,
    units: [...ALL_ARTICLES],
  },
];

const labels = (units: readonly Unit[]): string[] =>
  units.map(({ label }) => label);

test.describe("AC1: opening the page", () => {
  test("shows the cloud, statistics and words of all articles, up to 100 words", async ({
    view,
  }) => {
    await view.open();

    await view.expectUnit(ALL, DEFAULT_LIMIT);
    await view.expectSelectedTab("全記事");
  });

  test("draws the cloud from the words and their frequencies", async ({
    api,
    view,
  }) => {
    await view.open();
    const image = await view.image(ALL);

    const [first, second, ...rest] = ALL.words;
    if (first === undefined || second === undefined) {
      throw new Error("the test data has too few words");
    }
    api.setWords(ALL, [["灯籠", first[1]], second, ...rest]);
    await view.open();
    const withAnotherWord = await view.image(ALL);
    expect(withAnotherWord).not.toBe(image);

    api.setWords(ALL, [first, [second[0], first[1] - 1], ...rest]);
    await view.open();
    const withAnotherFrequency = await view.image(ALL);
    expect(withAnotherFrequency).not.toBe(image);
    expect(withAnotherFrequency).not.toBe(withAnotherWord);

    api.setWords(ALL, ALL.words);
    await view.open();
    expect(await view.image(ALL)).toBe(image);
  });

  for (const { analyzedAt, shown } of [
    { analyzedAt: "2026-12-16T21:03:12Z", shown: "2026/12/17 06:03" },
    // Midnight of the next month in Japan, with seconds that must not round up.
    { analyzedAt: "2026-01-31T15:04:59Z", shown: "2026/02/01 00:04" },
    // The next year in Japan, with the milliseconds that the API stores.
    { analyzedAt: "2025-12-31T23:59:00.000Z", shown: "2026/01/01 08:59" },
  ]) {
    test(`shows the last analysis of ${analyzedAt} in Japan time`, async ({
      api,
      view,
    }) => {
      api.setAnalyzedAt(analyzedAt);

      await view.open();

      await view.expectText(new RegExp(`最終解析\\s*${shown}(?![\\d:])`));
    });
  }
});

test.describe("AC2: changing the type of unit", () => {
  test("offers all articles, media, years and articles", async ({ view }) => {
    await view.open();

    await expect(view.tabs).toHaveText(["全記事", "媒体", "年", "記事"]);
  });

  for (const { tab, first, other, units } of TYPES) {
    test(`shows the first unit of ${tab}, then the chosen one, then all articles again`, async ({
      view,
    }) => {
      await view.open();
      const imageOfAll = await view.expectUnit(ALL, DEFAULT_LIMIT);

      await view.tab(tab).click();
      await view.expectSelectedTab(tab);
      const imageOfFirst = await view.expectUnit(first, DEFAULT_LIMIT, {
        after: imageOfAll,
      });

      await view.choose(other);
      await view.expectSelectedTab(tab);
      const imageOfOther = await view.expectUnit(other, DEFAULT_LIMIT, {
        after: imageOfFirst,
      });
      expect(imageOfOther).not.toBe(imageOfAll);

      await view.choose(ALL);
      await view.expectSelectedTab("全記事");
      expect(
        await view.expectUnit(ALL, DEFAULT_LIMIT, { after: imageOfOther }),
      ).toBe(imageOfAll);
    });

    test(`offers every unit of ${tab} and no other`, async ({ view }) => {
      await view.open();
      await view.tab(tab).click();

      if (tab === "記事") {
        await view.article.fill("");
        await expect(view.options).toHaveText(labels(units));
        return;
      }
      const select = tab === "媒体" ? view.source : view.year;
      await expect(select.getByRole("option")).toHaveText(labels(units));
      await expect(select.locator("option:checked")).toHaveText(first.label);
    });
  }
});

test.describe("AC3: finding an article by a part of its title", () => {
  const { reactState, reactMap, types, data, tests, diary } = ARTICLES;

  for (const { name, query, found } of [
    { name: "a part in the middle", query: "移行の手", found: [data] },
    { name: "several matches", query: "架空の", found: [reactMap, diary] },
    { name: "lower case", query: "react", found: [reactState, reactMap] },
    { name: "upper case", query: "TYPESCRIPT", found: [types] },
    {
      name: "full-width letters",
      query: "Ｒｅａｃｔ",
      found: [reactState, reactMap],
    },
    { name: "half-width digits", query: "2025", found: [diary] },
    { name: "half-width katakana", query: "ﾃﾞｰﾀ", found: [data] },
    { name: "full-width katakana", query: "テスト", found: [tests] },
    { name: "no match", query: "存在しない題名", found: [] },
  ]) {
    test(`keeps only the articles whose title has the text: ${name}`, async ({
      view,
    }) => {
      await view.open();
      await view.tab("記事").click();
      await view.article.fill("");
      await expect(view.options).toHaveText(labels(ALL_ARTICLES));

      await view.article.fill(query);

      await expect(view.options).toHaveText(labels(found));
    });
  }

  test("shows the article chosen among the matches", async ({ view }) => {
    await view.open();
    await view.tab("記事").click();
    const before = await view.image(reactState);
    await view.article.fill("react");

    await view.options.filter({ hasText: reactMap.label }).click();

    await view.expectUnit(reactMap, DEFAULT_LIMIT, { after: before });
  });

  test("lets the keyboard alone choose a match", async ({ view }) => {
    await view.open();
    await view.tab("記事").click();
    const before = await view.image(reactState);
    await view.article.fill("手順書");
    await expect(view.options).toHaveText([data.label]);

    await view.article.press("ArrowDown");
    await view.article.press("Enter");

    await view.expectUnit(data, DEFAULT_LIMIT, { after: before });
  });
});

test.describe("AC4: a word count from 1 to 300", () => {
  for (const { typed, count } of [
    { typed: "1", count: 1 },
    { typed: "2", count: 2 },
    { typed: "299", count: 299 },
    { typed: "300", count: 300 },
    { typed: " 25 ", count: 25 },
    { typed: "４８", count: 48 },
    { typed: "　１２　", count: 12 },
  ]) {
    test(`redraws the cloud and the table with ${String(count)} words for ${JSON.stringify(typed)}, without confirming`, async ({
      view,
    }) => {
      await view.open();
      const before = await view.expectUnit(ALL, DEFAULT_LIMIT);

      await view.limit.fill(typed);

      await view.image(ALL, { after: before });
      await view.expectTable(ALL.words.slice(0, count));
      await expect(view.limit).not.toHaveAttribute("aria-invalid", "true");
      await view.expectUrl(ALL, count);
    });
  }

  test("draws the same image again for the same count, without calling the API", async ({
    api,
    view,
  }) => {
    await view.open();
    const with100 = await view.image(ALL);
    const requests = [...api.requests];

    await view.limit.fill("30");
    const with30 = await view.image(ALL, { after: with100 });
    await view.limit.fill("300");
    const with300 = await view.image(ALL, { after: with30 });
    await view.limit.fill("100");
    const with100Again = await view.image(ALL, { after: with300 });

    expect(with300).not.toBe(with100);
    expect(with100Again).toBe(with100);
    expect(api.requests).toEqual(requests);
  });

  test("uses every word of a unit that has fewer words than the count", async ({
    view,
  }) => {
    await view.open("/?type=source&key=zenn&limit=2");
    const with2 = await view.expectUnit(ZENN, 2);

    await view.limit.fill("100");

    const with100 = await view.expectUnit(ZENN, 100, { after: with2 });
    await view.expectUrl(ZENN, 100);
    await view.limit.fill("2");
    await view.image(ZENN, { after: with100 });
    await view.limit.fill("3");
    expect(await view.image(ZENN, { after: with2 })).toBe(with100);
  });
});

test.describe("AC5: a word count that is not an integer from 1 to 300", () => {
  for (const { name, typed } of [
    // Named in words: Playwright takes titles that differ only in spaces for the same one.
    { name: "an empty input", typed: "" },
    { name: "only spaces", typed: "   " },
    ...[
      "0",
      "301",
      "３０１",
      "1000",
      "1.5",
      "1e2",
      "-1",
      "+5",
      "1 0",
      "abc",
    ].map((text) => ({ name: text, typed: text })),
  ]) {
    test(`tells the reason and redraws nothing for ${name}, until it is corrected`, async ({
      view,
    }) => {
      await view.open();
      const initial = await view.image(ALL);
      await view.limit.fill("40");
      const before = await view.expectUnit(ALL, 40, { after: initial });
      await view.expectUrl(ALL, 40);
      const url = view.page.url();
      const description = await view.limitDescription();

      await view.limit.fill(typed);

      await expect(view.limit).toHaveAttribute("aria-invalid", "true");
      await expect
        .poll(() => view.limitDescription(), "the reason is shown")
        .not.toBe(description);
      expect(await view.limitDescription()).toMatch(/[ぁ-んァ-ヶ一-龠]/);
      expect(await view.image(ALL)).toBe(before);
      await view.expectTable(ALL.words.slice(0, 40));
      expect(view.page.url()).toBe(url);

      await view.limit.fill("7");

      await view.expectUnit(ALL, 7, { after: before });
      await view.expectUrl(ALL, 7);
      await expect(view.limit).not.toHaveAttribute("aria-invalid", "true");
      await expect
        .poll(() => view.limitDescription(), "the reason is gone")
        .toBe(description);
    });
  }
});

test.describe("AC6: saving the image as PNG", () => {
  for (const { unit, limit, name } of [
    { unit: ALL, limit: 300, name: "wordcloud-all-all-300.png" },
    { unit: QIITA, limit: 1, name: "wordcloud-source-qiita-1.png" },
    // The count is the chosen one, though this unit has only three words.
    { unit: ZENN, limit: 100, name: "wordcloud-source-zenn-100.png" },
    { unit: YEAR_2025, limit: 50, name: "wordcloud-year-2025-50.png" },
    {
      unit: ARTICLES.reactState,
      limit: 20,
      name: "wordcloud-article-zenn-react-state-notes-20.png",
    },
  ]) {
    test(`saves the displayed image as ${name}`, async ({ view }) => {
      await view.open(
        `/?type=${unit.type}&key=${encodeURIComponent(unit.key)}&limit=${String(limit)}`,
      );
      await view.image(unit);

      expect(await view.save(unit)).toBe(name);
    });
  }

  test("follows the unit and the word count as they change", async ({
    view,
  }) => {
    await view.open();
    const first = await view.image(ALL);
    expect(await view.save(ALL)).toBe("wordcloud-all-all-100.png");

    await view.limit.fill("35");
    const second = await view.image(ALL, { after: first });
    expect(await view.save(ALL)).toBe("wordcloud-all-all-35.png");

    await view.choose(ARTICLES.data);
    await view.image(ARTICLES.data, { after: second });
    expect(await view.save(ARTICLES.data)).toBe(
      "wordcloud-article-qiita-f6a7b8c9d0-35.png",
    );
  });

  test("keeps the last valid word count in the name while the input is wrong", async ({
    view,
  }) => {
    await view.open("/?type=all&key=all&limit=40");
    await view.image(ALL);

    await view.limit.fill("301");
    await expect(view.limit).toHaveAttribute("aria-invalid", "true");
    await view.image(ALL);

    expect(await view.save(ALL)).toBe("wordcloud-all-all-40.png");
  });

  test("cannot be used while the cloud is being drawn, which is announced", async ({
    api,
    view,
  }) => {
    api.holdFonts();
    await view.open();

    await expect(view.drawing.first()).toBeAttached();
    await expect(view.download).toHaveAttribute("disabled");
    await expect(view.tabs).toHaveCount(4);
    for (const tab of await view.tabs.all()) {
      await expect(tab).toBeEnabled();
    }
    await expect(view.limit).toBeEnabled();

    await api.releaseFonts();

    await view.image(ALL);
    await expect(view.drawing).toHaveCount(0);
    expect(await view.save(ALL)).toBe("wordcloud-all-all-100.png");
  });
});

test.describe("AC7: the URL keeps the unit and the word count", () => {
  for (const { tab, unit, limit } of [
    { tab: "全記事", unit: ALL, limit: 15 },
    { tab: "媒体", unit: ZENN, limit: 2 },
    { tab: "年", unit: YEAR_2025, limit: 25 },
    { tab: "記事", unit: ARTICLES.reactMap, limit: 30 },
  ]) {
    test(`shows the same unit of ${tab}, word count and image when its URL is opened again`, async ({
      context,
      view,
    }) => {
      await view.open();
      const initial = await view.image(ALL);
      let chosen = initial;
      if (unit !== ALL) {
        await view.choose(unit);
        chosen = await view.image(unit, { after: initial });
      }
      await view.limit.fill(String(limit));
      const image = await view.expectUnit(unit, limit, { after: chosen });
      await view.expectUrl(unit, limit);

      const again = new ViewingPage(await context.newPage());
      await again.open(view.page.url());

      expect(await again.expectUnit(unit, limit)).toBe(image);
      await again.expectSelectedTab(tab);
      await again.expectUrl(unit, limit);
      if (unit.type === "source" || unit.type === "year") {
        const select = unit.type === "source" ? again.source : again.year;
        await expect(select.locator("option:checked")).toHaveText(unit.label);
      }
    });
  }

  test("does not add to the browser's history", async ({ view }) => {
    await view.open();
    const initial = await view.image(ALL);
    const length = await view.page.evaluate(() => window.history.length);

    await view.limit.fill("20");
    const second = await view.image(ALL, { after: initial });
    await view.choose(YEAR_2025);
    await view.image(YEAR_2025, { after: second });
    await view.expectUrl(YEAR_2025, 20);

    expect(await view.page.evaluate(() => window.history.length)).toBe(length);
  });

  for (const query of [
    "type=source&key=nowhere",
    "type=year&key=1999",
    "type=article&key=zenn%3Adeleted",
    "type=unknown&key=qiita",
    "type=year&key=qiita",
    "type=source",
    "key=qiita",
  ]) {
    test(`shows all articles when no unit matches ${query}`, async ({
      view,
    }) => {
      await view.open(`/?${query}&limit=12`);

      await view.expectUnit(ALL, 12);
      await view.expectSelectedTab("全記事");
    });
  }

  for (const limit of [
    "&limit=0",
    "&limit=301",
    "&limit=-1",
    "&limit=1.5",
    "&limit=1e2",
    "&limit=abc",
    "&limit=",
    "",
  ]) {
    test(`uses 100 words when the URL ends with ${JSON.stringify(limit)}`, async ({
      view,
    }) => {
      await view.open(`/?type=source&key=qiita${limit}`);

      await view.expectUnit(QIITA, 100);
      await expect(view.limit).not.toHaveAttribute("aria-invalid", "true");
    });
  }
});

test.describe("AC8: the table of words and frequencies", () => {
  test("lists the 300 drawn words by descending frequency", async ({
    view,
  }) => {
    await view.open("/?type=all&key=all&limit=300");
    await view.image(ALL);
    await view.showTable.click();

    await view.expectTable(ALL.words);
    const frequencies = (await view.rows()).map(([, frequency = ""]) =>
      Number(frequency.replaceAll(",", "")),
    );
    expect(frequencies).toHaveLength(300);
    expect(frequencies).toEqual(frequencies.toSorted((a, b) => b - a));
  });

  test("is closed at first, and opens and closes with its button", async ({
    view,
  }) => {
    await view.open();
    await view.image(ALL);
    await expect(view.showTable).toHaveAttribute("aria-expanded", "false");
    await expect(view.table).toBeHidden();

    await view.showTable.click();
    await expect(view.table).toBeVisible();
    await expect(view.hideTable).toHaveAttribute("aria-expanded", "true");
    await expect(view.showTable).toHaveCount(0);

    await view.hideTable.click();
    await expect(view.table).toBeHidden();
    await expect(view.showTable).toHaveAttribute("aria-expanded", "false");
  });
});

test.describe("AC9: before any analysis", () => {
  for (const address of ["/", "/?type=source&key=qiita&limit=20"]) {
    test(`tells that nothing is analyzed and disables the controls at ${address}`, async ({
      api,
      view,
    }) => {
      api.removeResults();

      await view.open(address);

      await expect(view.page.getByText("まだ解析されていません")).toBeVisible();
      await expect(view.tabs).toHaveCount(4);
      for (const control of [
        ...(await view.tabs.all()),
        ...(await view.page.getByRole("combobox").all()),
        view.limit,
        view.download,
      ]) {
        await expect(control).toHaveAttribute("disabled");
      }
      await expect(view.cloud(ALL)).toHaveCount(0);
      await expect(view.alert).toHaveCount(0);
    });
  }
});

const FAILURES: { target: "list" | "unit"; failure: Failure }[] = [
  { target: "list", failure: "error 500" },
  { target: "list", failure: "no connection" },
  { target: "unit", failure: "error 500" },
  { target: "unit", failure: "no connection" },
];

// Not a criterion of its own: docs/ui-design.md 2 settles what AC1 and AC2 leave open.
test.describe("AC1 and AC2: when the public API cannot be read", () => {
  for (const { target, failure } of FAILURES) {
    test(`tells it and reads the ${target} again on request after ${failure}`, async ({
      api,
      view,
    }) => {
      api.fail(target, failure);
      await view.open();
      await expect(view.alert).toBeVisible();

      api.recover();
      await view.reload.click();

      await view.expectUnit(ALL, DEFAULT_LIMIT);
      await expect(view.alert).toHaveCount(0);
      await expect(view.reload).toHaveCount(0);
    });
  }

  test("reads the chosen unit again after a change of the unit failed", async ({
    api,
    view,
  }) => {
    await view.open("/?type=all&key=all&limit=20");
    const before = await view.image(ALL);
    api.fail("unit", "error 500");
    await view.tab("媒体").click();
    await expect(view.alert).toBeVisible();

    api.recover();
    await view.reload.click();

    await view.expectUnit(QIITA, 20, { after: before });
    await view.expectSelectedTab("媒体");
    await expect(view.alert).toHaveCount(0);
  });
});

test.describe("AC10: no serious or critical violation of the axe rules", () => {
  interface State {
    name: string;
    /** Brings the page into the state, and waits until it is there. */
    reach: (view: ViewingPage, api: PublicApi) => Promise<void>;
  }

  const states: State[] = [
    {
      name: "no results",
      reach: async (view, api) => {
        api.removeResults();
        await view.open();
        await expect(
          view.page.getByText("まだ解析されていません"),
        ).toBeVisible();
      },
    },
    {
      name: "drawing",
      reach: async (view, api) => {
        api.holdFonts();
        await view.open();
        await expect(view.drawing.first()).toBeAttached();
        await expect(view.tabs).toHaveCount(4);
        await expect(view.download).toBeDisabled();
      },
    },
    {
      name: "all articles",
      reach: async (view) => {
        await view.open();
        await view.image(ALL);
      },
    },
    ...TYPES.map(({ tab, first }) => ({
      name: `a unit of ${tab}`,
      reach: async (view: ViewingPage) => {
        await view.open();
        await view.tab(tab).click();
        await view.image(first);
      },
    })),
    {
      name: "the open table",
      reach: async (view) => {
        await view.open();
        await view.image(ALL);
        await view.showTable.click();
        await expect(view.table).toBeVisible();
      },
    },
    {
      name: "the open candidates of articles",
      reach: async (view) => {
        await view.open();
        await view.tab("記事").click();
        await view.image(ARTICLES.reactState);
        await view.article.fill("react");
        await expect(view.options).toHaveCount(2);
      },
    },
    {
      name: "a wrong word count",
      reach: async (view) => {
        await view.open();
        await view.image(ALL);
        await view.limit.fill("301");
        await expect(view.limit).toHaveAttribute("aria-invalid", "true");
      },
    },
    {
      name: "a failure to read",
      reach: async (view, api) => {
        api.fail("list", "error 500");
        await view.open();
        await expect(view.alert).toBeVisible();
        await expect(view.reload).toBeVisible();
      },
    },
  ];

  for (const { name, reach } of states) {
    test(`has none with ${name}`, async ({ api, view }) => {
      await reach(view, api);

      const { violations } = await new AxeBuilder({
        page: view.page,
      }).analyze();

      const grave = violations
        .filter(({ impact }) => impact === "serious" || impact === "critical")
        .map(({ id, impact, nodes }) => ({
          id,
          impact,
          targets: nodes.map(({ target }) => target),
        }));
      expect(grave).toEqual([]);
    });
  }
});
