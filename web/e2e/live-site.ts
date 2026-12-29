/**
 * The published site, and what its public API really answered.
 *
 * The articles change, so no test may name a word or a number. What the page shows is
 * compared with the answer that this very page received: asking the API a second time could
 * give the result of a newer analysis.
 */
import type { BrowserContext, Response } from "@playwright/test";
import { expect } from "../../acceptance/viewing_page";
import type { Unit } from "../../acceptance/viewing_page_api";

type ListedUnit = Pick<Unit, "type" | "key" | "label">;

const UNITS_PATH = "/api/public/units";

export class LiveSite {
  readonly #answers = new Map<string, Response>();

  /** Has to be called before the page opens, or its first answers are missed. */
  static async watch(context: BrowserContext): Promise<LiveSite> {
    // The visits of a test are no visits. Google Analytics runs only on the published
    // host, so nothing else keeps them out of the statistics.
    await context.route(
      /^https:\/\/([^/]+\.)?(googletagmanager|google-analytics)\.com\//,
      (route) => route.abort(),
    );
    const site = new LiveSite();
    context.on("response", (response) => {
      const { pathname } = new URL(response.url());
      if (pathname.startsWith(UNITS_PATH)) {
        site.#answers.set(pathname, response);
      }
    });
    return site;
  }

  /** The units that can be chosen, without words and statistics: `received` gives those. */
  async units(): Promise<Unit[]> {
    const { units } = (await this.#answer(UNITS_PATH)) as {
      units: ListedUnit[];
    };
    expect(units.length, "published units").toBeGreaterThan(0);
    return units.map(({ type, key, label }) => ({
      type,
      key,
      label,
      stats: { articleCount: 0, totalTokens: 0, distinctTokens: 0 },
      words: [],
    }));
  }

  /** The first unit of a type, which is the one that its tab opens with. */
  async first(type: Unit["type"]): Promise<Unit> {
    const units = await this.units();
    const unit = units.find((each) => each.type === type);
    if (unit === undefined) {
      throw new Error(`the site has no unit of the type ${type}`);
    }
    return unit;
  }

  /** The words and statistics that the page received for a unit it has shown. */
  async received({ type, key }: ListedUnit): Promise<Unit> {
    const unit = (await this.#answer(
      `${UNITS_PATH}/${type}/${encodeURIComponent(key)}`,
    )) as Unit;
    expect(unit.words.length, "words of the unit").toBeGreaterThan(0);
    return unit;
  }

  async #answer(path: string): Promise<unknown> {
    await expect
      .poll(() => this.#answers.get(path)?.status(), {
        message: `the page receives ${path}`,
      })
      .toBe(200);
    return this.#answers.get(path)?.json();
  }
}
