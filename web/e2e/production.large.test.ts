/**
 * Browser tests of the published site: the real Worker, D1, Access and analyzed articles.
 *
 * The acceptance tests replace the public API, so they cannot see a broken deployment, an
 * empty database or a gap in Access. These can. They only read: nothing here signs in, saves
 * a setting, starts an analysis or sends the contact form.
 */
// The default export: an ES module cannot import the names of the CommonJS entry that the
// `paths` of tsconfig.json lead to.
import base from "@playwright/test";
import { expect, ViewingPage } from "../../acceptance/viewing_page";
import type { Unit } from "../../acceptance/viewing_page_api";
import { LiveSite } from "./live-site";

const test = base.extend<{ site: LiveSite; view: ViewingPage }>({
  site: async ({ context }, provide) => {
    await provide(await LiveSite.watch(context));
  },
  // Depends on `site`, so that no page opens before its answers are watched.
  view: async ({ site, page }, provide) => {
    expect(site).toBeDefined();
    await provide(new ViewingPage(page));
  },
});

const DEFAULT_LIMIT = 100;

async function expectShown(
  view: ViewingPage,
  unit: Unit,
  limit: number,
): Promise<void> {
  await view.expectStatistics(unit);
  await view.expectTable(unit.words.slice(0, limit));
}

test.describe("the viewing page", () => {
  test("draws the word cloud of all analyzed articles", async ({
    site,
    view,
  }) => {
    await view.open();

    const all = await site.received(await site.first("all"));
    await view.image(all);
    await view.expectSelectedTab("全記事");
    await expectShown(view, all, DEFAULT_LIMIT);
    await view.expectText(/最終解析\s*\d{4}\/\d{2}\/\d{2} \d{2}:\d{2}/);
  });

  test("shows both media, each with its own words", async ({ site, view }) => {
    await view.open();
    await view.image(await site.first("all"));

    const media = (await site.units()).filter(({ type }) => type === "source");
    // Zenn has no official API: when it stops answering, only Qiita is left here.
    expect(media.map(({ label }) => label)).toEqual(["Qiita", "Zenn"]);
    for (const medium of media) {
      await view.choose(medium);
      // Found by its name. The images may be the same: the unit of all articles holds only
      // those of one medium when the other could not be read.
      await view.image(medium);
      await expectShown(view, await site.received(medium), DEFAULT_LIMIT);
    }
  });

  test("finds an article by its title, and opens it again from the address", async ({
    site,
    view,
  }) => {
    await view.open();
    await view.image(await site.first("all"));

    const articles = (await site.units()).filter(
      ({ type }) => type === "article",
    );
    // Not the newest one: the tab opens with it, so its title would change nothing. And not
    // one whose title finds others too, as that of an article posted on both media does.
    const article = articles
      .slice(1)
      .find(
        ({ label }) =>
          articles.filter((other) => other.label.includes(label)).length === 1,
      );
    if (article === undefined) {
      throw new Error("the site has no article that its title alone finds");
    }
    await view.choose(article);
    const image = await view.image(article);
    await expectShown(view, await site.received(article), DEFAULT_LIMIT);
    await view.expectUrl(article, DEFAULT_LIMIT);

    await view.open(view.page.url());

    expect(await view.image(article)).toBe(image);
    await view.expectSelectedTab("記事");
  });

  test("draws the most words it offers, and saves the image as a PNG", async ({
    site,
    view,
  }) => {
    await view.open();
    const all = await site.received(await site.first("all"));
    const image = await view.image(all);

    await view.limit.fill("300");
    await view.image(all, { after: image });

    await expectShown(view, all, 300);
    expect(await view.save(all)).toBe("wordcloud-all-all-300.png");
  });
});

test.describe("the links at the end of the page", () => {
  test("lead to the privacy policy and back", async ({ view }) => {
    await view.open();

    await view.page
      .getByRole("link", { name: "プライバシーポリシー", exact: true })
      .click();
    await expect(
      view.page.getByRole("heading", {
        name: "プライバシーポリシー",
        level: 1,
      }),
    ).toBeVisible();

    await view.page.getByRole("link", { name: "ブログモに戻る" }).click();
    await expect(view.tab("全記事")).toBeVisible();
  });

  test("lead to a contact form that anyone can fill in", async ({ view }) => {
    await view.open();

    await view.page
      .getByRole("link", { name: "お問い合わせ", exact: true })
      .click();

    // A form that is closed, or that asks to sign in, has no button to send it.
    await expect(view.page).toHaveURL(/^https:\/\/docs\.google\.com\/forms\//);
    await expect(
      view.page.getByRole("button", { name: /^(送信|Submit)$/ }),
    ).toBeVisible();
  });
});

test.describe("the admin site, without signing in", () => {
  for (const path of ["/admin", "/admin/", "/%61dmin/"]) {
    test(`asks for the login instead of showing ${path}`, async ({ view }) => {
      await view.open(path);

      await expect(view.page).toHaveURL(
        /^https:\/\/[^/]+\.cloudflareaccess\.com\/cdn-cgi\/access\/login\//,
      );
      await expect(
        view.page.getByRole("button", { name: "今すぐ更新" }),
      ).toHaveCount(0);
    });
  }

  // Only GET: if the protection were broken, any other method would change the real settings.
  for (const path of [
    "/api/admin/settings",
    "/api/admin/excluded-words",
    "/api/admin/user-dictionary",
    "/api/admin/analysis",
  ]) {
    test(`gives nothing of ${path}`, async ({ request }) => {
      const response = await request.get(path, { maxRedirects: 0 });

      expect(response.status()).toBe(302);
      expect(response.headers().location).toMatch(
        /^https:\/\/[^/]+\.cloudflareaccess\.com\/cdn-cgi\/access\/login\//,
      );
    });
  }
});
