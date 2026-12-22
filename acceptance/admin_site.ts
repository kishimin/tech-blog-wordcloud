/**
 * The admin site as its owner finds it: by the roles and names of docs/ui-design.md 3.
 * Nothing here reads a color or a size.
 */
import { expect as baseExpect } from "@playwright/test";
import type { Locator, Page } from "@playwright/test";
import type { Entry } from "./admin_site_api";

export const expect = baseExpect.configure({ timeout: 15_000 });

export const SAVED_MESSAGE =
  "保存しました。解析を依頼しました（20 分以内に反映されます）";
export const REQUESTED_MESSAGE =
  "解析を依頼しました（20 分以内に反映されます）";

const POS_NAMES = { proper: "固有名詞", common: "普通名詞" };

export class AdminSite {
  readonly page: Page;
  readonly update: Locator;
  readonly runs: Locator;
  readonly qiita: Locator;
  readonly zenn: Locator;
  readonly saveAccounts: Locator;
  readonly pos: Locator;
  readonly savePos: Locator;
  readonly word: Locator;
  readonly addWord: Locator;
  readonly words: Locator;
  readonly surface: Locator;
  readonly reading: Locator;
  readonly normalizedForm: Locator;
  readonly entryPos: Locator;
  readonly addEntry: Locator;
  readonly entries: Locator;
  readonly status: Locator;
  readonly alert: Locator;
  readonly dialog: Locator;
  readonly reload: Locator;

  constructor(page: Page) {
    this.page = page;
    const state = this.section("解析の状態");
    const accounts = this.section("アカウント");
    const parts = this.section("品詞");
    const excluded = this.section("除外語");
    const dictionary = this.section("ユーザー辞書");
    const button = (within: Locator, name: string): Locator =>
      within.getByRole("button", { name, exact: true });
    const textbox = (within: Locator, name: string): Locator =>
      within.getByRole("textbox", { name, exact: true });
    this.update = button(state, "今すぐ更新");
    this.runs = rowsOf(state);
    this.qiita = textbox(accounts, "Qiita のユーザー ID");
    this.zenn = textbox(accounts, "Zenn のユーザー名");
    this.saveAccounts = button(accounts, "保存");
    this.pos = parts.getByRole("group", { name: "数える品詞" });
    this.savePos = button(parts, "保存");
    this.word = textbox(excluded, "語");
    this.addWord = button(excluded, "追加");
    this.words = excluded.getByRole("listitem");
    this.surface = textbox(dictionary, "表層形");
    this.reading = textbox(dictionary, "読み（カタカナ）");
    this.normalizedForm = textbox(dictionary, "正規化形");
    this.entryPos = dictionary.getByRole("combobox", {
      name: "品詞",
      exact: true,
    });
    this.addEntry = button(dictionary, "追加");
    this.entries = rowsOf(dictionary);
    this.status = page.getByRole("status");
    this.alert = page.getByRole("alert");
    this.dialog = page.getByRole("dialog");
    this.reload = page.getByRole("button", { name: "再読み込み", exact: true });
  }

  section(name: string): Locator {
    return this.page.getByRole("region", { name, exact: true });
  }

  /** Opens the site, and waits until all that is saved is shown. */
  async open(): Promise<void> {
    await this.page.goto("/admin/");
    await expect(this.saveAccounts).toBeEnabled();
    await expect(this.savePos).toBeEnabled();
    await expect(this.addWord).toBeEnabled();
    await expect(this.addEntry).toBeEnabled();
    await expect(
      this.runs.first().or(this.page.getByText("まだ解析の依頼がありません")),
    ).toBeVisible();
  }

  partOfSpeech(name: string): Locator {
    return this.pos.getByRole("checkbox", { name, exact: true });
  }

  /** The names of the parts of speech that are checked. */
  async checkedPos(): Promise<string[]> {
    const checked: string[] = [];
    for (const label of await this.pos.getByRole("checkbox").all()) {
      if (await label.isChecked()) {
        checked.push(await nameOf(label));
      }
    }
    return checked;
  }

  removal(name: string): Locator {
    return this.page.getByRole("button", {
      name: `「${name}」を削除`,
      exact: true,
    });
  }

  async fillEntry(entry: Entry): Promise<void> {
    await this.surface.fill(entry.surface);
    await this.reading.fill(entry.reading);
    await this.normalizedForm.fill(entry.normalizedForm);
    await this.entryPos.selectOption({ label: POS_NAMES[entry.pos] });
  }

  async expectWords(words: string[]): Promise<void> {
    await expect(this.words).toHaveCount(words.length);
    for (const [index, word] of words.entries()) {
      await expect(this.words.nth(index)).toContainText(word);
    }
  }

  async expectEntries(entries: Entry[]): Promise<void> {
    await expect(this.entries).toHaveCount(entries.length);
    for (const [index, entry] of entries.entries()) {
      const cells = cellsOf(this.entries.nth(index));
      await expect(cells.nth(0)).toHaveText(entry.surface);
      await expect(cells.nth(1)).toHaveText(entry.reading);
      await expect(cells.nth(2)).toHaveText(entry.normalizedForm);
      await expect(cells.nth(3)).toHaveText(POS_NAMES[entry.pos]);
    }
  }

  /** Expects a row of the runs to show these texts, in the order of its columns. */
  async expectRun(index: number, texts: (string | RegExp)[]): Promise<void> {
    const cells = cellsOf(this.runs.nth(index));
    for (const [column, text] of texts.entries()) {
      await expect(cells.nth(column)).toContainText(text);
    }
  }

  /** Expects `field` to be marked wrong, and `reason` to be tied to it and visible. */
  async expectReason(field: Locator, reason: string): Promise<void> {
    await expect(field).toHaveAccessibleDescription(new RegExp(escape(reason)));
    await expect(
      this.page.getByText(reason, { exact: true }).first(),
    ).toBeVisible();
  }

  /** Confirms the open dialog, which must ask about `name`. */
  async confirmRemoval(name: string): Promise<void> {
    await expect(this.dialog).toHaveAccessibleName(`「${name}」を削除しますか`);
    await this.dialog
      .getByRole("button", { name: "削除する", exact: true })
      .click();
    await expect(this.dialog).toHaveCount(0);
  }

  get cancel(): Locator {
    return this.dialog.getByRole("button", { name: "キャンセル", exact: true });
  }
}

function rowsOf(section: Locator): Locator {
  // The row of the headers has no cell.
  return section
    .getByRole("table")
    .getByRole("row")
    .filter({ has: section.page().getByRole("cell") });
}

function cellsOf(row: Locator): Locator {
  return row.getByRole("cell").or(row.getByRole("rowheader"));
}

async function nameOf(checkbox: Locator): Promise<string> {
  return checkbox.evaluate((element) => {
    if (!(element instanceof HTMLInputElement)) {
      throw new Error("the part of speech is not an input");
    }
    return element.labels?.[0]?.textContent.trim() ?? "";
  });
}

function escape(text: string): string {
  return text.replaceAll(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
