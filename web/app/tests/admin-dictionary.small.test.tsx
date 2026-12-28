// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import { AdminApiError } from "../src/admin/admin-api";
import type { Entry } from "../src/admin/settings";
import {
  alerts,
  DONE,
  ENGINE,
  fakeAdminApi,
  reasonOf,
  renderAdmin,
  section,
  status,
  submit,
  WAITING,
} from "./support/admin-page";
import { button, click, type } from "./support/page";

const SAVED_MESSAGE =
  "保存しました。解析を依頼しました（通常は数分で反映されます）";
const TURBINE: Entry = {
  surface: "架空タービン",
  reading: "カクウタービン",
  normalizedForm: "架空の羽根車",
  pos: "common",
};

const input = (name: string) =>
  screen.getByRole<HTMLInputElement>("textbox", { name });
const surface = () => input("表層形");
const reading = () => input("読み（カタカナ）");
const normalizedForm = () => input("正規化形");
const pos = () =>
  screen.getByRole<HTMLSelectElement>("combobox", { name: "品詞" });
const add = () =>
  section("ユーザー辞書").getByRole<HTMLButtonElement>("button", {
    name: "追加",
  });
const rows = () =>
  section("ユーザー辞書")
    .queryAllByRole("row")
    .map((row) => [...row.children].map(({ textContent }) => textContent));

const fill = async (entry: Entry) => {
  await type(surface(), entry.surface);
  await type(reading(), entry.reading);
  await type(normalizedForm(), entry.normalizedForm);
  await type(pos(), entry.pos);
};

describe("the entries", () => {
  test("are shown with the names of their parts of speech", async () => {
    const api = fakeAdminApi();
    api.fetchEntries.mockResolvedValue([ENGINE, TURBINE]);
    await renderAdmin(api);

    expect(rows()).toEqual([
      ["表層形", "読み", "正規化形", "品詞", "操作"],
      ["架空エンジン", "カクウエンジン", "架空の機関", "固有名詞", "削除"],
      ["架空タービン", "カクウタービン", "架空の羽根車", "普通名詞", "削除"],
    ]);
  });

  test("are told to be none", async () => {
    const api = fakeAdminApi();
    api.fetchEntries.mockResolvedValue([]);
    await renderAdmin(api);

    expect(
      section("ユーザー辞書").getByText("まだ登録がありません"),
    ).toBeTruthy();
    expect(rows()).toEqual([]);
  });

  test("lose one that is confirmed to be removed", async () => {
    const api = await renderAdmin();
    api.fetchEntries.mockResolvedValue([]);
    api.fetchRuns.mockResolvedValue([WAITING, DONE]);

    await click(button("「架空エンジン」を削除"));
    expect(api.removeEntry).not.toHaveBeenCalled();
    await click(button("削除する"));

    expect(api.removeEntry.mock.calls).toEqual([["架空エンジン"]]);
    expect(api.removeWord).not.toHaveBeenCalled();
    expect(rows()).toEqual([]);
    expect(status()).toBe(SAVED_MESSAGE);
    expect(document.activeElement).toBe(
      screen.getByRole("region", { name: "ユーザー辞書" }),
    );
  });
});

describe("adding an entry", () => {
  test("sends it normalized, and shows the entries as they are then", async () => {
    const api = await renderAdmin();
    api.fetchEntries.mockResolvedValue([ENGINE, TURBINE]);
    api.fetchRuns.mockResolvedValue([WAITING, DONE]);
    await fill({ ...TURBINE, surface: " 架空タービン ", reading: "ｶｸｳﾀｰﾋﾞﾝ" });

    await click(add());

    expect(api.addEntry.mock.calls).toEqual([[TURBINE]]);
    expect(rows()).toHaveLength(3);
    expect([surface().value, reading().value, normalizedForm().value]).toEqual([
      "",
      "",
      "",
    ]);
    expect(status()).toBe(SAVED_MESSAGE);
  });

  test("starts from a proper noun, and can go back to it", async () => {
    const api = await renderAdmin();
    expect([...pos().options].map(({ text }) => text)).toEqual([
      "固有名詞",
      "普通名詞",
    ]);
    await fill({ ...TURBINE, pos: "common" });
    await type(pos(), "proper");

    expect(await submit(surface())).toBe(false);

    expect(api.addEntry.mock.calls).toEqual([[{ ...TURBINE, pos: "proper" }]]);
  });

  test("tells the reason at every wrong input, and goes to the first", async () => {
    const api = await renderAdmin();
    await type(reading(), "かな");

    await click(add());

    expect(reasonOf(surface())).toBe("1〜50 文字で入力してください");
    expect(reasonOf(reading())).toBe("カタカナ 1〜100 文字で入力してください");
    expect(reasonOf(normalizedForm())).toBe("1〜50 文字で入力してください");
    expect(document.activeElement).toBe(surface());
    expect(api.addEntry).not.toHaveBeenCalled();
  });

  test("takes a dot as the normalized form but not as the surface", async () => {
    await renderAdmin();
    await fill({ ...TURBINE, surface: "..", normalizedForm: "." });

    await click(add());

    expect(reasonOf(surface())).toBe("「.」と「..」は登録できません");
    expect(reasonOf(normalizedForm())).toBeNull();
  });

  test("tells at the surface that it is already there", async () => {
    const api = fakeAdminApi();
    api.addEntry.mockRejectedValueOnce(new AdminApiError("conflict"));
    await renderAdmin(api);
    await fill(TURBINE);

    await click(add());

    expect(reasonOf(surface())).toBe("すでにあります");
    expect(document.activeElement).toBe(surface());
    expect(alerts()).toEqual([]);
    expect(reading().value).toBe(TURBINE.reading);
  });

  test("keeps the inputs when it fails", async () => {
    const api = fakeAdminApi();
    api.addEntry.mockRejectedValueOnce(new AdminApiError("invalid"));
    await renderAdmin(api);
    await fill(TURBINE);

    await click(add());

    expect(alerts()).toEqual([
      "保存できませんでした。入力の内容を確かめてください",
    ]);
    expect(surface().value).toBe(TURBINE.surface);
  });
});

describe("the list of the sections", () => {
  test("has all five in the order of the page", async () => {
    await renderAdmin();

    const names = [
      "解析の状態",
      "アカウント",
      "品詞",
      "除外語",
      "ユーザー辞書",
    ];
    expect(
      [...screen.getByRole("navigation").querySelectorAll("a")].map(
        ({ textContent }) => textContent,
      ),
    ).toEqual(names);
    expect(
      screen
        .getAllByRole("heading", { level: 2 })
        .map(({ textContent }) => textContent),
    ).toEqual(names);
  });
});
