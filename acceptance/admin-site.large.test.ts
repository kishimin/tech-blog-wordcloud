/**
 * Acceptance test for Issue #8: the admin site in a real browser.
 *
 * Each `describe` is one acceptance criterion, numbered in the order of the Issue. The page is
 * the built one; only the admin API is replaced. What the API itself does, and the whole of
 * AC1, is in admin-api.medium.test.ts (docs/design.md 7.3).
 */
import { AxeBuilder } from "@axe-core/playwright";
import { test as base } from "@playwright/test";
import {
  AdminSite,
  expect,
  REQUESTED_MESSAGE,
  SAVED_MESSAGE,
} from "./admin_site";
import {
  AdminApi,
  ENGINE,
  FINISHED_RUNS,
  LANTERN,
  SAVED,
} from "./admin_site_api";
import type { Entry, Failure, Resource, Run } from "./admin_site_api";

const test = base.extend<{ api: AdminApi; site: AdminSite }>({
  api: async ({ context, baseURL }, provide) => {
    if (baseURL === undefined) {
      throw new Error("the Playwright configuration has no baseURL");
    }
    const api = new AdminApi(new URL(baseURL).origin);
    await api.install(context);
    await provide(api);
    expect(api.unexpected, "requests that must never be made").toEqual([]);
  },
  // Depends on `api`, so that no page opens before the API is replaced.
  site: async ({ api, page }, provide) => {
    expect(api.changes).toEqual([]);
    await provide(new AdminSite(page));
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
  test.setTimeout(60_000);
});

const ALL_POS = [
  "名詞",
  "代名詞",
  "形状詞",
  "連体詞",
  "副詞",
  "接続詞",
  "感動詞",
  "動詞",
  "形容詞",
  "助動詞",
  "助詞",
  "接頭辞",
  "接尾辞",
  "記号",
  "補助記号",
  "空白",
];

const NEW_ENTRY: Entry = {
  surface: "架空タービン",
  reading: "カクウタービン",
  normalizedForm: "架空の羽根車",
  pos: "common",
};

/** Every change that the site can make, as its owner makes it. */
const CHANGES: {
  name: string;
  make: (site: AdminSite) => Promise<void>;
  /** How the message of a failure begins. */
  failed: string;
}[] = [
  {
    name: "saving the accounts",
    make: async (site) => {
      await site.qiita.fill("kakuu-new");
      await site.saveAccounts.click();
    },
    failed: "保存できませんでした。",
  },
  {
    name: "saving the parts of speech",
    make: async (site) => {
      await site.partOfSpeech("副詞").check();
      await site.savePos.click();
    },
    failed: "保存できませんでした。",
  },
  {
    name: "adding an excluded word",
    make: async (site) => {
      await site.word.fill("ため");
      await site.addWord.click();
    },
    failed: "保存できませんでした。",
  },
  {
    name: "removing an excluded word",
    make: async (site) => {
      await site.removal("こと").click();
      await site.confirmRemoval("こと");
    },
    failed: "削除できませんでした。",
  },
  {
    name: "adding a dictionary entry",
    make: async (site) => {
      await site.fillEntry(NEW_ENTRY);
      await site.addEntry.click();
    },
    failed: "保存できませんでした。",
  },
  {
    name: "removing a dictionary entry",
    make: async (site) => {
      await site.removal(ENGINE.surface).click();
      await site.confirmRemoval(ENGINE.surface);
    },
    failed: "削除できませんでした。",
  },
];

test.describe("AC2: saving the accounts and the parts of speech", () => {
  test("shows what is saved", async ({ site }) => {
    await site.open();

    await expect(site.qiita).toHaveValue(SAVED.qiitaUserId);
    await expect(site.zenn).toHaveValue(SAVED.zennUsername);
    await expect(site.pos.getByRole("checkbox")).toHaveCount(ALL_POS.length);
    for (const [index, name] of ALL_POS.entries()) {
      await expect(
        site.pos.getByRole("checkbox").nth(index),
      ).toHaveAccessibleName(name);
    }
    expect(new Set(await site.checkedPos())).toEqual(
      new Set(SAVED.includedPos),
    );
  });

  test("saves the accounts, but not the unsaved parts of speech", async ({
    api,
    site,
  }) => {
    await site.open();
    await site.partOfSpeech("副詞").check();
    await site.qiita.fill(" kakuu-new ");
    await site.zenn.fill("");

    await site.saveAccounts.click();

    await expect(site.status.filter({ hasText: SAVED_MESSAGE })).toBeVisible();
    expect(api.changes).toEqual([
      {
        method: "PUT",
        path: "/settings",
        body: { ...SAVED, qiitaUserId: "kakuu-new", zennUsername: "" },
      },
    ]);
    await site.open();
    await expect(site.qiita).toHaveValue("kakuu-new");
    await expect(site.zenn).toHaveValue("");
  });

  test("saves the parts of speech, but not the unsaved accounts", async ({
    api,
    site,
  }) => {
    await site.open();
    await site.qiita.fill("not-saved");
    await site.partOfSpeech("動詞").uncheck();
    await site.partOfSpeech("副詞").check();

    await site.savePos.click();

    await expect(site.status.filter({ hasText: SAVED_MESSAGE })).toBeVisible();
    expect(api.changes).toHaveLength(1);
    expect(api.settings).toMatchObject({
      qiitaUserId: SAVED.qiitaUserId,
      zennUsername: SAVED.zennUsername,
    });
    const saved = ["名詞", "形状詞", "形容詞", "副詞"];
    expect(new Set(api.settings.includedPos)).toEqual(new Set(saved));
    await site.open();
    expect(new Set(await site.checkedPos())).toEqual(new Set(saved));
  });

  test("keeps the accounts saved just before when it saves the parts of speech", async ({
    api,
    site,
  }) => {
    await site.open();
    await site.zenn.fill("kakuu-second");
    await site.saveAccounts.click();
    await expect.poll(() => api.settings.zennUsername).toBe("kakuu-second");
    await expect(site.savePos).toBeEnabled();

    await site.partOfSpeech("感動詞").check();
    await site.savePos.click();

    await expect.poll(() => api.settings.includedPos).toContain("感動詞");
    expect(api.settings.zennUsername).toBe("kakuu-second");
  });

  for (const typed of ["架空", "a/b", "a b", "k".repeat(41)]) {
    test(`tells the reason and saves nothing for the account ${typed}`, async ({
      api,
      site,
    }) => {
      await site.open();
      for (const field of [site.qiita, site.zenn]) {
        const before = await field.inputValue();
        await field.fill(typed);
        await site.saveAccounts.click();
        await site.expectReason(
          field,
          "英数字・_・- の 40 文字以内で入力してください",
        );
        await expect(field).toHaveAttribute("aria-invalid", "true");
        await expect(field).toBeFocused();
        await field.fill(before);
      }
      expect(api.changes).toEqual([]);
    });
  }
});

test.describe("AC3: the excluded words", () => {
  test("are shown, and follow what is added and removed", async ({
    api,
    site,
  }) => {
    await site.open();
    await site.expectWords(["こと", "もの"]);

    await site.word.fill("　ＡＢＣ ");
    await site.addWord.click();

    await site.expectWords(["ABC", "こと", "もの"]);
    await expect(site.word).toHaveValue("");
    expect(api.changes).toEqual([
      { method: "POST", path: "/excluded-words", body: { word: "ABC" } },
    ]);

    await site.removal("こと").click();
    await site.confirmRemoval("こと");

    await site.expectWords(["ABC", "もの"]);
    expect(api.changes.at(-1)).toMatchObject({
      method: "DELETE",
      path: "/excluded-words/こと",
    });
  });

  test("can hold a word that has a meaning in a URL", async ({ api, site }) => {
    api.words = ["a/b?c#d%"];
    await site.open();

    await site.removal("a/b?c#d%").click();
    await site.confirmRemoval("a/b?c#d%");

    await expect(site.words).toHaveCount(0);
    expect(api.changes).toMatchObject([{ path: "/excluded-words/a/b?c#d%" }]);
  });

  test("are not added twice, which is told at the input", async ({ site }) => {
    await site.open();
    await site.word.fill("こと");
    await site.addWord.click();

    await site.expectReason(site.word, "すでにあります");
    await site.expectWords(["こと", "もの"]);
    await expect(site.word).toHaveValue("こと");
    await expect(site.status.filter({ hasText: SAVED_MESSAGE })).toHaveCount(0);

    await site.word.fill("ため");
    await site.addWord.click();
    await site.expectWords(["こと", "ため", "もの"]);
    await expect(site.page.getByText("すでにあります")).toHaveCount(0);
  });

  for (const { name, typed, reason } of [
    { name: "nothing", typed: "", reason: "1〜50 文字で入力してください" },
    {
      name: "only spaces",
      typed: " 　",
      reason: "1〜50 文字で入力してください",
    },
    {
      name: "51 characters",
      typed: "あ".repeat(51),
      reason: "1〜50 文字で入力してください",
    },
    { name: "two dots", typed: "..", reason: "「.」と「..」は登録できません" },
  ]) {
    test(`are not added for ${name}, with the reason at the input`, async ({
      api,
      site,
    }) => {
      await site.open();
      await site.word.fill(typed);
      await site.addWord.click();

      await site.expectReason(site.word, reason);
      await expect(site.word).toHaveAttribute("aria-invalid", "true");
      expect(api.changes).toEqual([]);
    });
  }
});

test.describe("AC4: the user dictionary", () => {
  test("is shown, and follows what is added and removed", async ({
    api,
    site,
  }) => {
    await site.open();
    await site.expectEntries([ENGINE, LANTERN]);

    await site.fillEntry({ ...NEW_ENTRY, reading: "ｶｸｳﾀｰﾋﾞﾝ" });
    await site.addEntry.click();

    await site.expectEntries([ENGINE, NEW_ENTRY, LANTERN]);
    expect(api.changes).toEqual([
      { method: "POST", path: "/user-dictionary", body: NEW_ENTRY },
    ]);
    for (const field of [site.surface, site.reading, site.normalizedForm]) {
      await expect(field).toHaveValue("");
    }

    await site.removal(ENGINE.surface).click();
    await site.confirmRemoval(ENGINE.surface);

    await site.expectEntries([NEW_ENTRY, LANTERN]);
  });

  const READING = "カタカナ 1〜100 文字で入力してください";
  const LENGTH = "1〜50 文字で入力してください";
  for (const { name, wrong, field, reason } of [
    {
      name: "a reading in hiragana",
      wrong: { reading: "かくう" },
      field: "reading",
      reason: READING,
    },
    {
      name: "a reading in kanji",
      wrong: { reading: "架空" },
      field: "reading",
      reason: READING,
    },
    {
      name: "an empty reading",
      wrong: { reading: "" },
      field: "reading",
      reason: READING,
    },
    {
      name: "a reading of 101 characters",
      wrong: { reading: "ア".repeat(101) },
      field: "reading",
      reason: READING,
    },
    {
      name: "an empty surface",
      wrong: { surface: "" },
      field: "surface",
      reason: LENGTH,
    },
    {
      name: "a surface of 51 characters",
      wrong: { surface: "あ".repeat(51) },
      field: "surface",
      reason: LENGTH,
    },
    {
      name: "a dot as the surface",
      wrong: { surface: "." },
      field: "surface",
      reason: "「.」と「..」は登録できません",
    },
    {
      name: "an empty normalized form",
      wrong: { normalizedForm: "" },
      field: "normalizedForm",
      reason: LENGTH,
    },
    {
      name: "a normalized form of 51 characters",
      wrong: { normalizedForm: "あ".repeat(51) },
      field: "normalizedForm",
      reason: LENGTH,
    },
  ] as const) {
    test(`does not take ${name}, with the reason at the input`, async ({
      api,
      site,
    }) => {
      await site.open();
      await site.fillEntry({ ...NEW_ENTRY, ...wrong });
      await site.addEntry.click();

      await site.expectReason(site[field], reason);
      await expect(site[field]).toHaveAttribute("aria-invalid", "true");
      await expect(site[field]).toBeFocused();
      expect(api.changes).toEqual([]);
      await site.expectEntries([ENGINE, LANTERN]);

      await site.fillEntry(NEW_ENTRY);
      await site.addEntry.click();
      await site.expectEntries([ENGINE, NEW_ENTRY, LANTERN]);
      await expect(site.page.getByText(reason, { exact: true })).toHaveCount(0);
    });
  }

  test("does not take a surface twice, which is told at the input", async ({
    site,
  }) => {
    await site.open();
    await site.fillEntry({ ...NEW_ENTRY, surface: ENGINE.surface });
    await site.addEntry.click();

    await site.expectReason(site.surface, "すでにあります");
    await site.expectEntries([ENGINE, LANTERN]);
  });
});

test.describe("AC5: no part of speech", () => {
  test("is not saved, with the reason at the choices", async ({
    api,
    site,
  }) => {
    await site.open();
    for (const name of SAVED.includedPos) {
      await site.partOfSpeech(name).uncheck();
    }
    await site.savePos.click();

    await site.expectReason(site.pos, "品詞を 1 つ以上選んでください");
    expect(api.changes).toEqual([]);

    await site.partOfSpeech("名詞").check();
    await site.savePos.click();
    await expect.poll(() => api.settings.includedPos).toEqual(["名詞"]);
    await expect(
      site.page.getByText("品詞を 1 つ以上選んでください"),
    ).toHaveCount(0);
  });
});

test.describe("AC6: a change that succeeds", () => {
  for (const { name, make } of CHANGES) {
    test(`tells that it is saved and the analysis asked for: ${name}`, async ({
      api,
      site,
    }) => {
      await site.open();
      await make(site);

      await expect(
        site.status.filter({ hasText: SAVED_MESSAGE }),
      ).toBeVisible();
      await expect(site.alert).toHaveCount(0);
      await site.expectRun(0, ["03/10 12:09", "設定", "待機中"]);
      expect(api.changes).toHaveLength(1);
    });
  }
});

test.describe("AC7: a change that cannot be saved", () => {
  const failures: { failure: Failure; reason: string }[] = [
    { failure: 400, reason: "入力の内容を確かめてください" },
    {
      failure: 403,
      reason: "ログインの期限が切れました。ページを読み込み直してください",
    },
    { failure: 500, reason: "サーバーでエラーが起きました" },
    { failure: "no connection", reason: "通信できませんでした" },
  ];

  for (const { name, make, failed } of CHANGES) {
    for (const { failure, reason } of failures) {
      test(`tells the reason of ${String(failure)}: ${name}`, async ({
        api,
        site,
      }) => {
        api.refuseChanges(failure);
        await site.open();
        await make(site);

        await expect(site.alert).toContainText(`${failed}${reason}`);
        await expect(
          site.status.filter({ hasText: SAVED_MESSAGE }),
        ).toHaveCount(0);
        await site.expectWords(["こと", "もの"]);
        await site.expectEntries([ENGINE, LANTERN]);
        await expect(site.runs).toHaveCount(FINISHED_RUNS.length);
      });
    }
  }

  test("tells that a word was already removed", async ({ api, site }) => {
    await site.open();
    api.refuseChanges(404);
    await site.removal("こと").click();
    await site.confirmRemoval("こと");

    await expect(site.alert).toContainText(
      "削除できませんでした。すでに削除されています",
    );
  });

  test("keeps the input, so that it can be saved again", async ({
    api,
    site,
  }) => {
    api.refuseChanges(500);
    await site.open();
    await site.fillEntry(NEW_ENTRY);
    await site.addEntry.click();
    await expect(site.alert).toBeVisible();
    await expect(site.surface).toHaveValue(NEW_ENTRY.surface);

    api.recover();
    await site.addEntry.click();

    await site.expectEntries([ENGINE, NEW_ENTRY, LANTERN]);
    await expect(site.alert).toHaveCount(0);
    await expect(site.status.filter({ hasText: SAVED_MESSAGE })).toBeVisible();
  });
});

test.describe("AC8: updating now", () => {
  test("adds a waiting request at the head of the list", async ({
    api,
    site,
  }) => {
    await site.open();
    await expect(site.update).toBeEnabled();

    await site.update.click();

    await site.expectRun(0, ["03/10 12:09", "手動", "待機中"]);
    await expect(site.runs).toHaveCount(FINISHED_RUNS.length + 1);
    await expect(
      site.status.filter({ hasText: REQUESTED_MESSAGE }),
    ).toBeVisible();
    await expect(site.update).toBeDisabled();
    expect(api.changes).toEqual([
      { method: "POST", path: "/analysis", body: undefined },
    ]);
  });

  for (const status of ["queued", "in_progress"] as const) {
    test(`cannot be asked for while a request is ${status}, until it ends`, async ({
      api,
      page,
      site,
    }) => {
      await page.clock.install();
      const run: Run = {
        reason: "schedule",
        requestedAt: "2026-03-10T21:00:00.000Z",
        status,
        url: null,
      };
      // Not the newest one: any request that has not ended counts.
      const [newest, ...older] = FINISHED_RUNS;
      if (newest === undefined) {
        throw new Error("the test data has no run");
      }
      api.runs = [newest, run, ...older];
      await site.open();
      await expect(site.update).toBeDisabled();

      api.runs = [newest, { ...run, status: "success" }, ...older];
      await page.clock.runFor(31_000);

      await expect(site.update).toBeEnabled();
    });
  }

  test("tells the reason when it fails, and can be tried again", async ({
    api,
    site,
  }) => {
    api.refuseChanges(500);
    await site.open();
    await site.update.click();

    await expect(site.alert).toContainText(
      "解析を依頼できませんでした。サーバーでエラーが起きました",
    );
    await expect(site.runs).toHaveCount(FINISHED_RUNS.length);
    await expect(site.update).toBeEnabled();
  });
});

test.describe("AC9: the state of the analyses", () => {
  test("shows the reason, the time in Japan and the state of each, with a link if there is one", async ({
    api,
    site,
  }) => {
    const [first, second, third] = FINISHED_RUNS;
    if (first === undefined || second === undefined || third === undefined) {
      throw new Error("the test data has too few runs");
    }
    api.runs = [
      {
        ...first,
        reason: "manual",
        requestedAt: "2026-03-10T14:59:59.999Z",
        status: "queued",
        url: null,
      },
      {
        ...first,
        requestedAt: "2026-03-10T00:00:00.000Z",
        status: "in_progress",
      },
      ...FINISHED_RUNS,
    ];
    await site.open();

    await expect(site.runs).toHaveCount(5);
    await site.expectRun(0, [/^03\/10 23:59$/, /^手動$/, "待機中"]);
    await site.expectRun(1, [/^03\/10 09:00$/, /^設定$/, "実行中"]);
    await site.expectRun(2, [/^03\/10 00:04$/, /^設定$/, "成功"]);
    await site.expectRun(3, [/^03\/09 06:00$/, /^定期$/, "失敗"]);
    await site.expectRun(4, [/^01\/01 00:00$/, /^手動$/, "成功"]);
    const urls = [null, first.url, first.url, second.url, null];
    for (const [index, url] of urls.entries()) {
      const link = site.runs
        .nth(index)
        .getByRole("link", { name: "GitHub で見る" });
      if (url === null) {
        await expect(link).toHaveCount(0);
      } else {
        await expect(link).toHaveAttribute("href", url);
      }
    }
  });

  // That there are at most 10 is up to the API, and tested there.
  test("shows every request that the API gives", async ({ api, site }) => {
    const [run] = FINISHED_RUNS;
    if (run === undefined) {
      throw new Error("the test data has no run");
    }
    api.runs = Array.from({ length: 10 }, () => run);
    await site.open();

    await expect(site.runs).toHaveCount(10);
  });

  test("tells that there is no request yet", async ({ api, site }) => {
    api.runs = [];
    await site.open();

    await expect(
      site.page.getByText("まだ解析の依頼がありません"),
    ).toBeVisible();
    await expect(site.runs).toHaveCount(0);
    await expect(site.update).toBeEnabled();
  });
});

test.describe("AC10: confirming a removal", () => {
  for (const { kind, name } of [
    { kind: "an excluded word", name: "こと" },
    { kind: "a dictionary entry", name: ENGINE.surface },
  ]) {
    for (const way of ["the button", "Escape"]) {
      test(`removes nothing when ${kind} is given up with ${way}`, async ({
        api,
        site,
      }) => {
        await site.open();
        await site.removal(name).click();
        await expect(site.dialog).toHaveAccessibleName(
          `「${name}」を削除しますか`,
        );
        await expect(site.cancel).toBeFocused();
        expect(api.changes, "nothing is removed before the answer").toEqual([]);

        if (way === "Escape") {
          await site.page.keyboard.press("Escape");
        } else {
          await site.cancel.click();
        }

        await expect(site.dialog).toHaveCount(0);
        await expect(site.removal(name)).toBeFocused();
        await site.expectWords(["こと", "もの"]);
        await site.expectEntries([ENGINE, LANTERN]);
        expect(api.changes).toEqual([]);
      });
    }
  }
});

// Not a criterion of its own: docs/ui-design.md 3 settles what these criteria leave open.
test.describe("AC2, AC3, AC4 and AC9: when the admin API cannot be read", () => {
  for (const resource of [
    "/settings",
    "/excluded-words",
    "/user-dictionary",
    "/analysis",
  ] satisfies Resource[]) {
    test(`tells it and reads ${resource} again on request`, async ({
      api,
      site,
    }) => {
      api.failReading(resource, 500);
      await site.page.goto("/admin/");
      await expect(
        site.alert.filter({ hasText: "読み込めませんでした" }).first(),
      ).toBeVisible();

      api.recover();
      await site.reload.first().click();

      await expect(site.alert).toHaveCount(0);
      await expect(site.qiita).toHaveValue(SAVED.qiitaUserId);
      await site.expectWords(["こと", "もの"]);
      await site.expectEntries([ENGINE, LANTERN]);
      await expect(site.runs).toHaveCount(FINISHED_RUNS.length);
    });
  }
});

test.describe("AC11: no serious or critical violation of the axe rules", () => {
  const states: {
    name: string;
    reach: (site: AdminSite, api: AdminApi) => Promise<void>;
  }[] = [
    { name: "what is saved", reach: (site) => site.open() },
    {
      name: "a request that is waiting",
      reach: async (site) => {
        await site.open();
        await site.update.click();
        await expect(site.update).toBeDisabled();
        await site.expectRun(0, ["", "手動", "待機中"]);
      },
    },
    {
      name: "a change that succeeded",
      reach: async (site) => {
        await site.open();
        await site.saveAccounts.click();
        await expect(
          site.status.filter({ hasText: SAVED_MESSAGE }),
        ).toBeVisible();
      },
    },
    {
      name: "wrong inputs",
      reach: async (site) => {
        await site.open();
        await site.qiita.fill("架空");
        await site.saveAccounts.click();
        await site.addWord.click();
        await site.addEntry.click();
        for (const field of [site.qiita, site.word, site.surface]) {
          await expect(field).toHaveAttribute("aria-invalid", "true");
        }
      },
    },
    {
      name: "a change that failed",
      reach: async (site, api) => {
        api.refuseChanges(500);
        await site.open();
        await site.saveAccounts.click();
        await expect(site.alert).toBeVisible();
      },
    },
    {
      name: "the open confirmation",
      reach: async (site) => {
        await site.open();
        await site.removal("こと").click();
        await expect(site.dialog).toBeVisible();
      },
    },
    {
      name: "nothing registered",
      reach: async (site, api) => {
        api.words = [];
        api.entries = [];
        api.runs = [];
        await site.open();
      },
    },
    {
      name: "a failure to read",
      reach: async (site, api) => {
        api.failReading("/settings", 500);
        await site.page.goto("/admin/");
        await expect(site.reload.first()).toBeVisible();
      },
    },
  ];

  for (const { name, reach } of states) {
    test(`has none with ${name}`, async ({ api, site }) => {
      await reach(site, api);

      const { violations } = await new AxeBuilder({
        page: site.page,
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
