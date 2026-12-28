// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import { AdminApiError } from "../src/admin/admin-api";
import {
  alerts,
  DONE,
  fakeAdminApi,
  held,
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

const word = () =>
  screen.getByRole<HTMLInputElement>("textbox", { name: "語" });
const add = () =>
  section("除外語").getByRole<HTMLButtonElement>("button", { name: "追加" });
const listed = () =>
  section("除外語")
    .queryAllByRole("listitem")
    .map(({ firstChild }) => firstChild?.textContent);

describe("adding an excluded word", () => {
  test("sends it normalized, and shows the list as it is then", async () => {
    const api = await renderAdmin();
    expect(listed()).toEqual(["こと", "もの"]);
    api.fetchWords.mockResolvedValue(["ABC", "こと", "もの"]);
    api.fetchRuns.mockResolvedValue([WAITING, DONE]);
    await type(word(), " ＡＢＣ");

    await click(add());

    expect(api.addWord.mock.calls).toEqual([["ABC"]]);
    expect(listed()).toEqual(["ABC", "こと", "もの"]);
    expect(word().value).toBe("");
    expect(status()).toBe(SAVED_MESSAGE);
    expect(section("解析の状態").getByText("待機中")).toBeTruthy();
  });

  test.each([
    { typed: " ", reason: "1〜50 文字で入力してください" },
    { typed: "あ".repeat(51), reason: "1〜50 文字で入力してください" },
    { typed: "．", reason: "「.」と「..」は登録できません" },
  ])(
    "is refused for $typed with the reason at the input",
    async ({ typed, reason }) => {
      const api = await renderAdmin();
      await type(word(), typed);

      await click(add());

      expect(reasonOf(word())).toBe(reason);
      expect(document.activeElement).toBe(word());
      expect(api.addWord).not.toHaveBeenCalled();
    },
  );

  test("tells at the input that it is already there", async () => {
    const api = fakeAdminApi();
    api.addWord.mockRejectedValueOnce(new AdminApiError("conflict"));
    await renderAdmin(api);
    await type(word(), "こと");

    await click(add());

    expect(reasonOf(word())).toBe("すでにあります");
    expect(document.activeElement).toBe(word());
    expect(word().value).toBe("こと");
    expect(alerts()).toEqual([]);
    expect(status()).toBe("");
  });

  test("can be asked for with the Enter key", async () => {
    const api = await renderAdmin();
    await type(word(), "ため");

    expect(await submit(word())).toBe(false);

    expect(api.addWord.mock.calls).toEqual([["ため"]]);
  });

  test("keeps the input when it fails", async () => {
    const api = fakeAdminApi();
    api.addWord.mockRejectedValueOnce(new AdminApiError("unreachable"));
    await renderAdmin(api);
    await type(word(), "ため");

    await click(add());

    expect(alerts()).toEqual(["保存できませんでした。通信できませんでした"]);
    expect(word().value).toBe("ため");
    expect(reasonOf(word())).toBeNull();
  });

  test("waits for the change before", async () => {
    const api = fakeAdminApi();
    const { send, accept } = held();
    api.addWord.mockImplementation(send);
    await renderAdmin(api);
    await type(word(), "ため");

    await click(add());

    expect(add().disabled).toBe(true);
    expect(button("「こと」を削除").disabled).toBe(true);
    await accept();
    expect(add().disabled).toBe(false);
  });

  test("keeps the next word that was typed meanwhile", async () => {
    const api = fakeAdminApi();
    const { send, accept } = held();
    api.addWord.mockImplementation(send);
    await renderAdmin(api);
    await type(word(), "ため");
    await click(add());

    await type(word(), "ほう");
    await accept();

    expect(word().value).toBe("ほう");
  });

  test("can be typed also while the list cannot be read", async () => {
    const api = fakeAdminApi();
    api.fetchWords.mockRejectedValue(new Error("500"));
    await renderAdmin(api);

    await type(word(), "ため");
    await click(section("除外語").getByRole("button", { name: "再読み込み" }));

    expect(word().value).toBe("ため");
    expect(alerts()).toEqual(["読み込めませんでした"]);
  });
});

describe("removing an excluded word", () => {
  const dialog = () => screen.queryByRole<HTMLDialogElement>("dialog");

  test("is asked about first, and sends nothing until it is confirmed", async () => {
    const api = await renderAdmin();
    api.fetchWords.mockResolvedValue(["もの"]);
    api.fetchRuns.mockResolvedValue([WAITING, DONE]);

    await click(button("「こと」を削除"));

    expect(
      screen.getByRole("dialog", { name: "「こと」を削除しますか" }),
    ).toBeTruthy();
    expect(dialog()?.open).toBe(true);
    expect(api.removeWord).not.toHaveBeenCalled();

    await click(button("削除する"));

    expect(dialog()).toBeNull();
    expect(api.removeWord.mock.calls).toEqual([["こと"]]);
    expect(listed()).toEqual(["もの"]);
    expect(status()).toBe(SAVED_MESSAGE);
    // The button of the word is gone.
    expect(document.activeElement).toBe(
      screen.getByRole("region", { name: "除外語" }),
    );
  });

  test("does nothing when it is given up", async () => {
    const api = await renderAdmin();
    await click(button("「こと」を削除"));

    await click(button("キャンセル"));

    expect(dialog()).toBeNull();
    expect(api.removeWord).not.toHaveBeenCalled();
    expect(api.fetchWords).toHaveBeenCalledTimes(1);
  });

  test("offers to give up before it offers to remove", async () => {
    await renderAdmin();
    await click(button("「こと」を削除"));

    expect(
      [...(dialog()?.querySelectorAll("button") ?? [])].map(
        ({ textContent }) => textContent,
      ),
    ).toEqual(["キャンセル", "削除する"]);
  });

  test("tells the reason when it fails, and reads the list again", async () => {
    const api = fakeAdminApi();
    api.removeWord.mockRejectedValueOnce(new AdminApiError("missing"));
    await renderAdmin(api);
    api.fetchWords.mockResolvedValue(["もの"]);

    await click(button("「こと」を削除"));
    await click(button("削除する"));

    expect(alerts()).toEqual(["削除できませんでした。すでに削除されています"]);
    expect(listed()).toEqual(["もの"]);
  });
});

describe("no excluded word", () => {
  test("is told", async () => {
    const api = fakeAdminApi();
    api.fetchWords.mockResolvedValue([]);
    await renderAdmin(api);

    const shown = section("除外語");
    expect(shown.getByText("まだ登録がありません")).toBeTruthy();
    expect(shown.queryByRole("list")).toBeNull();
  });
});
