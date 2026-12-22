/**
 * The viewing page as its users find it: by the roles and names of docs/ui-design.md 2, the
 * URL and the saved file. Nothing here reads a color or a size.
 */
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { expect as baseExpect } from "@playwright/test";
import type { Locator, Page } from "@playwright/test";
import type { Unit, Word } from "./viewing_page_api";

/** Leaves room for drawing 300 words on the two cores of a CI runner. */
export const expect = baseExpect.configure({ timeout: 15_000 });

const PNG_SIGNATURE = "89504e470d0a1a0a";

/** Short enough to print when two images are not as expected. */
function digest(bytes: Buffer): string {
  return createHash("sha256").update(bytes).digest("hex");
}

async function pngOf(cloud: Locator): Promise<Buffer> {
  const base64 = await cloud.evaluate(async (element) => {
    if (!(element instanceof HTMLCanvasElement)) {
      throw new Error("the word cloud is not a canvas");
    }
    const blob = await new Promise<Blob | null>((resolve) => {
      element.toBlob(resolve, "image/png");
    });
    if (blob === null) {
      throw new Error("the canvas gives no PNG");
    }
    let binary = "";
    for (const byte of new Uint8Array(await blob.arrayBuffer())) {
      binary += String.fromCharCode(byte);
    }
    return btoa(binary);
  });
  return Buffer.from(base64, "base64");
}

export class ViewingPage {
  readonly page: Page;
  readonly tabs: Locator;
  readonly source: Locator;
  readonly year: Locator;
  readonly article: Locator;
  readonly options: Locator;
  readonly limit: Locator;
  readonly download: Locator;
  readonly showTable: Locator;
  readonly hideTable: Locator;
  readonly table: Locator;
  readonly alert: Locator;
  readonly reload: Locator;
  /** The live region that tells that the cloud is being drawn. */
  readonly drawing: Locator;

  constructor(page: Page) {
    this.page = page;
    this.tabs = page.getByRole("tablist").getByRole("tab");
    this.source = page.getByRole("combobox", { name: "媒体", exact: true });
    this.year = page.getByRole("combobox", { name: "年", exact: true });
    this.article = page.getByRole("combobox", {
      name: "記事（題名で検索）",
      exact: true,
    });
    this.options = page.getByRole("listbox").getByRole("option");
    this.limit = page.getByRole("textbox", {
      name: "単語数（1〜300）",
      exact: true,
    });
    this.download = page.getByRole("button", {
      name: "PNG をダウンロード",
      exact: true,
    });
    this.showTable = page.getByRole("button", {
      name: "語と頻度の表を表示",
      exact: true,
    });
    this.hideTable = page.getByRole("button", {
      name: "語と頻度の表を隠す",
      exact: true,
    });
    this.table = page.getByRole("table");
    this.alert = page
      .getByRole("alert")
      .filter({ hasText: "読み込めませんでした" });
    this.reload = page.getByRole("button", { name: "再読み込み", exact: true });
    this.drawing = page
      .locator('[aria-live="polite"], [aria-live="assertive"], [role="status"]')
      .filter({ hasText: "描画中" });
  }

  async open(address = "/"): Promise<void> {
    // "load" would wait for the fonts, which some tests hold back.
    await this.page.goto(address, { waitUntil: "domcontentloaded" });
  }

  tab(name: string): Locator {
    return this.tabs.and(this.page.getByRole("tab", { name, exact: true }));
  }

  cloud(unit: Unit): Locator {
    return this.page.getByRole("img", { name: unit.label });
  }

  /**
   * The digest of the finished image of `unit`. After a change, give the digest of the image
   * before it as `after`: the finished state of that one must not pass for the new one.
   */
  async image(unit: Unit, options: { after?: string } = {}): Promise<string> {
    const cloud = this.cloud(unit);
    await expect(cloud).toBeVisible();
    await expect(this.download).toBeEnabled();
    let previous = "";
    await expect
      .poll(
        async () => {
          const current = (await this.download.isEnabled())
            ? digest(await pngOf(cloud))
            : "";
          const finished =
            current !== "" && current === previous && current !== options.after;
          previous = current;
          return finished;
        },
        {
          message:
            options.after === undefined
              ? "the word cloud is finished"
              : "the word cloud is finished, and is not the image before",
          intervals: [100],
        },
      )
      .toBe(true);
    return previous;
  }

  /** Expects the open table to hold exactly these words, in this order. */
  async expectTable(words: readonly Word[]): Promise<void> {
    if (!(await this.table.isVisible())) {
      await this.showTable.click();
    }
    await expect(this.table.getByRole("columnheader")).toHaveText([
      "語",
      "頻度",
    ]);
    await expect
      .poll(() => this.rows())
      .toEqual(
        words.map(([word, count]) => [word, count.toLocaleString("en-US")]),
      );
  }

  async rows(): Promise<string[][]> {
    const texts = await this.table
      .getByRole("cell")
      .or(this.table.getByRole("rowheader"))
      .allInnerTexts();
    const cells = texts.map((text) => text.trim());
    return Array.from({ length: Math.ceil(cells.length / 2) }, (_, row) =>
      cells.slice(row * 2, row * 2 + 2),
    );
  }

  /** Expects the text alternative to name the unit and its five most frequent words. */
  async expectAlternative(unit: Unit): Promise<void> {
    const top = unit.words.slice(0, 5).map(([word]) => word);
    await expect(this.cloud(unit)).toHaveAccessibleName(
      new RegExp([unit.label, ...top].join("[\\s\\S]*")),
    );
    const sixth = unit.words[5];
    if (sixth !== undefined) {
      await expect(this.cloud(unit)).not.toHaveAccessibleName(
        new RegExp(sixth[0]),
      );
    }
  }

  async expectStatistics({ stats }: Unit): Promise<void> {
    const shown: [string, number][] = [
      ["記事数", stats.articleCount],
      ["延べ語数", stats.totalTokens],
      ["異なり語数", stats.distinctTokens],
    ];
    for (const [name, value] of shown) {
      await this.expectText(
        new RegExp(
          `${name}[\\s:：]*${value.toLocaleString("en-US")}(?![\\d,.])`,
        ),
      );
    }
  }

  async expectText(text: RegExp): Promise<void> {
    await expect(this.page.locator("body")).toContainText(text, {
      useInnerText: true,
    });
  }

  /** Expects everything the page shows of a unit, and returns the digest of its image. */
  async expectUnit(
    unit: Unit,
    limit: number,
    options: { after?: string } = {},
  ): Promise<string> {
    const image = await this.image(unit, options);
    await this.expectAlternative(unit);
    await this.expectStatistics(unit);
    await expect(this.limit).toHaveValue(String(limit));
    await this.expectTable(unit.words.slice(0, limit));
    return image;
  }

  async expectSelectedTab(name: string): Promise<void> {
    await expect(this.tab(name)).toHaveAttribute("aria-selected", "true");
    await expect(
      this.page.getByRole("tab", { selected: true }),
      "only one tab is selected",
    ).toHaveCount(1);
  }

  async expectUrl(unit: Unit, limit: number): Promise<void> {
    await expect
      .poll(() => {
        const { pathname, searchParams } = new URL(this.page.url());
        return { pathname, ...Object.fromEntries(searchParams) };
      })
      .toEqual({
        pathname: "/",
        type: unit.type,
        key: unit.key,
        limit: String(limit),
      });
  }

  /** The visible text that `aria-describedby` ties to the word count. */
  async limitDescription(): Promise<string> {
    const ids = (await this.limit.getAttribute("aria-describedby")) ?? "";
    const texts: string[] = [];
    for (const id of ids.split(/\s+/).filter((each) => each !== "")) {
      texts.push(
        ...(await this.page
          .locator(`[id="${id}"]`)
          .filter({ visible: true })
          .allInnerTexts()),
      );
    }
    return texts.join("\n").trim();
  }

  /** Chooses a unit as a user does: by its tab, then in the list of that type. */
  async choose(unit: Unit): Promise<void> {
    switch (unit.type) {
      case "all":
        await this.tab("全記事").click();
        break;
      case "source":
        await this.tab("媒体").click();
        await this.source.selectOption({ label: unit.label });
        break;
      case "year":
        await this.tab("年").click();
        await this.year.selectOption({ label: unit.label });
        break;
      case "article":
        await this.tab("記事").click();
        await this.article.fill(unit.label);
        await this.options.filter({ hasText: unit.label }).click();
        break;
    }
  }

  /**
   * Saves the image, and expects the file to be a PNG with the same bytes as the canvas
   * gives. Returns the name of the file.
   */
  async save(unit: Unit): Promise<string> {
    const saving = this.page.waitForEvent("download");
    await this.download.click();
    const download = await saving;
    const saved = await readFile(await download.path());
    baseExpect(saved.subarray(0, 8).toString("hex")).toBe(PNG_SIGNATURE);
    baseExpect(digest(saved), "the saved file is the displayed image").toBe(
      digest(await pngOf(this.cloud(unit))),
    );
    return download.suggestedFilename();
  }
}
