// @vitest-environment happy-dom
// @vitest-environment-options { "settings": { "handleDisabledFileLoadingAsSuccess": true } }
import { describe, expect, test } from "vitest";
import { startAnalytics, type MeasuredPage } from "../src/analytics";

const PRODUCTION = "tech-blog-wordcloud.kishimin.workers.dev";

const pageOn = (hostname: string): MeasuredPage => ({
  // A document of its own for each test. happy-dom does not fetch its scripts.
  document: document.implementation.createHTMLDocument(""),
  location: { hostname },
});

const scriptsOf = (page: MeasuredPage): string[] =>
  [...page.document.querySelectorAll("script")].map(({ src }) => src);

/** The commands as gtag.js reads them, which has to be `Arguments` objects. */
const commandsOf = (page: MeasuredPage): unknown[][] =>
  (page.dataLayer ?? []).map((command) => {
    expect(Object.prototype.toString.call(command)).toBe("[object Arguments]");
    return Array.from<unknown>(command);
  });

describe("on the published site", () => {
  test("loads the tag of the property once, without holding up the page", () => {
    const page = pageOn(PRODUCTION);

    startAnalytics(page);

    expect(scriptsOf(page)).toEqual([
      "https://www.googletagmanager.com/gtag/js?id=G-P773QEES6J",
    ]);
    expect(page.document.head.querySelector("script")?.async).toBe(true);
  });

  test("tells what may be stored before it measures the page", () => {
    const page = pageOn(PRODUCTION);

    startAnalytics(page);

    const commands = commandsOf(page);
    expect(commands.map(([name]) => name)).toEqual([
      "consent",
      "consent",
      "js",
      "config",
    ]);
    expect(commands[2]?.[1]).toBeInstanceOf(Date);
    expect(commands[3]).toEqual(["config", "G-P773QEES6J"]);
  });

  test("never allows ads, and no measurement cookie where consent is needed", () => {
    const page = pageOn(PRODUCTION);
    const noAds = {
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied",
    };

    startAnalytics(page);

    const [elsewhere, withConsent] = commandsOf(page);
    expect(elsewhere).toEqual([
      "consent",
      "default",
      { ...noAds, analytics_storage: "granted" },
    ]);
    expect(withConsent).toMatchObject([
      "consent",
      "default",
      { ...noAds, analytics_storage: "denied" },
    ]);
    expect(withConsent?.[2]).toHaveProperty(
      "region",
      expect.arrayContaining(["DE", "FR", "IS", "NO", "GB", "CH"]),
    );
  });
});

describe("anywhere else", () => {
  test.each([
    "localhost",
    "127.0.0.1",
    "",
    `preview.${PRODUCTION}`,
    `${PRODUCTION}.example.com`,
  ])("asks Google for nothing on %j", (hostname) => {
    const page = pageOn(hostname);

    startAnalytics(page);

    expect(scriptsOf(page)).toEqual([]);
    expect(page.dataLayer).toBeUndefined();
  });
});
