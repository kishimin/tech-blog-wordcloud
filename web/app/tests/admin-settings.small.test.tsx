// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import { AdminApiError } from "../src/admin/admin-api";
import {
  alerts,
  DONE,
  fakeAdminApi,
  held,
  loseFocus,
  reasonOf,
  renderAdmin,
  SAVED,
  section,
  status,
  submit,
  WAITING,
} from "./support/admin-page";
import { button, click, type } from "./support/page";

const SAVED_MESSAGE =
  "保存しました。解析を依頼しました（通常は数分で反映されます）";

const input = (name: string) =>
  screen.getByRole<HTMLInputElement>("textbox", { name });
const qiita = () => input("Qiita のユーザー ID");
const zenn = () => input("Zenn のユーザー名");
const save = (name: string) =>
  section(name).getByRole<HTMLButtonElement>("button", { name: "保存" });
const pos = (name: string) =>
  screen.getByRole<HTMLInputElement>("checkbox", { name });

describe("the accounts", () => {
  test("are shown as they are saved", async () => {
    await renderAdmin();

    expect(qiita().value).toBe(SAVED.qiitaUserId);
    expect(zenn().value).toBe(SAVED.zennUsername);
  });

  test("are saved normalized, with the parts of speech as they are saved", async () => {
    const api = await renderAdmin();
    api.fetchRuns.mockResolvedValue([WAITING, DONE]);
    await type(qiita(), " ｎｅｗ ");
    await type(zenn(), "");
    await click(pos("副詞"));

    await click(save("アカウント"));

    expect(api.saveSettings.mock.calls).toEqual([
      [
        {
          qiitaUserId: "new",
          zennUsername: "",
          includedPos: SAVED.includedPos,
        },
      ],
    ]);
    expect(status()).toBe(SAVED_MESSAGE);
    expect(qiita().value).toBe("new");
    expect(section("解析の状態").getByText("待機中")).toBeTruthy();
  });

  test("can be saved with the Enter key", async () => {
    const api = await renderAdmin();
    await type(qiita(), "new");

    expect(await submit(qiita())).toBe(false);

    expect(api.saveSettings.mock.calls).toEqual([
      [{ ...SAVED, qiitaUserId: "new" }],
    ]);
  });

  test("are not saved while one is wrong, which is told at the input", async () => {
    const api = await renderAdmin();
    await type(zenn(), "架空");
    await click(save("アカウント"));

    const reason = "英数字・_・- の 40 文字以内で入力してください";
    expect(reasonOf(zenn())).toBe(reason);
    expect(zenn().getAttribute("aria-invalid")).toBe("true");
    expect(reasonOf(qiita())).toBeNull();
    expect(qiita().getAttribute("aria-invalid")).toBeNull();
    expect(document.activeElement).toBe(zenn());
    expect(api.saveSettings).not.toHaveBeenCalled();
    expect(zenn().value).toBe("架空");

    await type(zenn(), "kakuu");
    expect(reasonOf(zenn())).toBeNull();
    await click(save("アカウント"));
    expect(api.saveSettings.mock.calls).toEqual([
      [{ ...SAVED, zennUsername: "kakuu" }],
    ]);
  });

  test("give the focus to the first of two wrong inputs", async () => {
    await renderAdmin();
    await type(qiita(), "a b");
    await type(zenn(), "a b");

    await click(save("アカウント"));

    expect(reasonOf(zenn())).not.toBeNull();
    expect(document.activeElement).toBe(qiita());
  });

  test("are not turned back by the other form when only the answer was lost", async () => {
    const api = await renderAdmin();
    api.saveSettings.mockRejectedValueOnce(new AdminApiError("unreachable"));
    const kept = { ...SAVED, qiitaUserId: "new" };
    api.fetchSettings.mockResolvedValue(kept);
    await type(qiita(), "new");
    await click(save("アカウント"));

    await click(save("品詞"));

    expect(api.saveSettings).toHaveBeenLastCalledWith(kept);
  });

  test("cannot be saved after a failure until they are read again", async () => {
    const api = await renderAdmin();
    api.saveSettings.mockRejectedValueOnce(new AdminApiError("unreachable"));
    const { send, refuse } = held();
    const kept = { ...SAVED, qiitaUserId: "new" };
    api.fetchSettings
      .mockImplementationOnce(() => send().then(() => kept))
      .mockResolvedValue(kept);
    const disabled = () =>
      [save("アカウント"), save("品詞")].map((each) => each.disabled);
    await type(qiita(), "new");

    await click(save("アカウント"));
    expect(disabled()).toEqual([true, true]);
    await refuse(new Error("500"));
    expect(disabled()).toEqual([true, true]);
    await click(
      section("アカウント").getByRole("button", { name: "再読み込み" }),
    );

    expect(disabled()).toEqual([false, false]);
    await click(save("品詞"));
    expect(api.saveSettings).toHaveBeenLastCalledWith(kept);
  });

  test("stay typed when they cannot be saved", async () => {
    const api = fakeAdminApi();
    api.saveSettings.mockRejectedValue(new AdminApiError("server"));
    await renderAdmin(api);
    await type(qiita(), "new");

    await click(save("アカウント"));

    expect(alerts()).toEqual([
      "保存できませんでした。サーバーでエラーが起きました",
    ]);
    expect(qiita().value).toBe("new");
    // What was not saved does not go along with the other form either.
    await click(save("品詞"));
    expect(api.saveSettings).toHaveBeenLastCalledWith(SAVED);
  });
});

describe("the parts of speech", () => {
  test("are all 16, and the saved ones are chosen", async () => {
    await renderAdmin();

    const all = section("品詞").getAllByRole<HTMLInputElement>("checkbox");
    expect(all).toHaveLength(16);
    expect(
      all
        .filter(({ checked }) => checked)
        .map(({ labels }) => labels?.[0]?.textContent),
    ).toEqual(["名詞", "動詞"]);
    expect(screen.getByRole("group", { name: "数える品詞" })).toBeTruthy();
  });

  test("are saved in the order of the contract, with the accounts as they are saved", async () => {
    const api = await renderAdmin();
    api.fetchRuns.mockResolvedValue([WAITING, DONE]);
    await type(qiita(), "not-saved");
    await click(pos("副詞"));
    await click(pos("名詞"));

    await click(save("品詞"));

    expect(api.saveSettings.mock.calls).toEqual([
      [{ ...SAVED, includedPos: ["副詞", "動詞"] }],
    ]);
    expect(status()).toBe(SAVED_MESSAGE);
  });

  test("go along with the accounts that were saved before", async () => {
    const api = await renderAdmin();
    await type(qiita(), "new");
    await click(save("アカウント"));

    await click(pos("副詞"));
    await click(save("品詞"));

    expect(api.saveSettings).toHaveBeenLastCalledWith({
      ...SAVED,
      qiitaUserId: "new",
      includedPos: ["名詞", "副詞", "動詞"],
    });
  });

  test("are not saved when none is chosen, which is told at the choices", async () => {
    const api = await renderAdmin();
    const group = () => screen.getByRole("group", { name: "数える品詞" });
    await click(pos("名詞"));
    await click(pos("動詞"));
    expect(reasonOf(group())).toBeNull();

    await click(save("品詞"));

    expect(reasonOf(group())).toBe("品詞を 1 つ以上選んでください");
    expect(document.activeElement).toBe(pos("名詞"));
    expect(api.saveSettings).not.toHaveBeenCalled();

    expect(await submit(pos("名詞"))).toBe(false);
    await click(pos("空白"));
    expect(reasonOf(group())).toBeNull();
    await click(save("品詞"));
    expect(api.saveSettings).toHaveBeenLastCalledWith({
      ...SAVED,
      includedPos: ["空白"],
    });
  });
});

describe("while a change is being sent", () => {
  test("no other change can be asked for", async () => {
    const api = fakeAdminApi();
    const { send, accept } = held();
    api.saveSettings.mockImplementation(send);
    await renderAdmin(api);

    const add = (name: string) =>
      section(name).getByRole<HTMLButtonElement>("button", { name: "追加" });
    const disabled = () =>
      [
        save("アカウント"),
        save("品詞"),
        button("今すぐ更新"),
        add("除外語"),
        button("「こと」を削除"),
        add("ユーザー辞書"),
        button("「架空エンジン」を削除"),
      ].map((each) => each.disabled);
    expect(disabled()).toEqual(Array(7).fill(false));

    await click(save("アカウント"));

    expect(disabled()).toEqual(Array(7).fill(true));
    await accept();
    expect(disabled()).toEqual(Array(7).fill(false));
  });

  test("the focus waits at the button that sent it", async () => {
    const api = fakeAdminApi();
    const { send, accept } = held();
    api.saveSettings.mockImplementation(send);
    await renderAdmin(api);
    save("アカウント").focus();
    await click(save("アカウント"));
    loseFocus();
    expect(document.activeElement).toBe(document.body);

    await accept();

    expect(document.activeElement).toBe(save("アカウント"));
  });

  test("the focus is not taken from where the owner went", async () => {
    const api = fakeAdminApi();
    const { send, accept } = held();
    api.saveSettings.mockImplementation(send);
    await renderAdmin(api);
    save("アカウント").focus();
    await click(save("アカウント"));
    zenn().focus();

    await accept();

    expect(document.activeElement).toBe(zenn());
  });
});

describe("the settings that cannot be read", () => {
  test("are told in both sections, and shown after reading them again", async () => {
    const api = fakeAdminApi();
    api.fetchSettings.mockRejectedValueOnce(new Error("500"));
    await renderAdmin(api);
    expect(alerts()).toEqual(["読み込めませんでした", "読み込めませんでした"]);

    await click(section("品詞").getByRole("button", { name: "再読み込み" }));

    expect(alerts()).toEqual([]);
    expect(qiita().value).toBe(SAVED.qiitaUserId);
    expect(pos("動詞").checked).toBe(true);
  });
});

describe("the list of the sections", () => {
  const links = () => [
    ...screen
      .getByRole("navigation", { name: "節の一覧" })
      .querySelectorAll("a"),
  ];

  test("leads to each section", async () => {
    await renderAdmin();

    for (const link of links()) {
      const id = link.getAttribute("href")?.slice(1) ?? "";
      expect(document.getElementById(id)).toBe(
        screen.getByRole("region", { name: link.textContent }),
      );
    }
    expect(
      links()
        .map(({ textContent }) => textContent)
        .slice(0, 3),
    ).toEqual(["解析の状態", "アカウント", "品詞"]);
  });

  test("marks the one that was chosen last", async () => {
    const marked = () =>
      links()
        .filter((link) => link.getAttribute("aria-current") === "location")
        .map(({ textContent }) => textContent);
    await renderAdmin();
    expect(marked()).toEqual(["解析の状態"]);

    await click(screen.getByRole("link", { name: "品詞" }));

    expect(marked()).toEqual(["品詞"]);
  });

  test("marks the one that the address names", async () => {
    // renderAdmin's cleanup puts the address back.
    window.location.hash = "#accounts";
    await renderAdmin();

    expect(
      screen
        .getByRole("link", { name: "アカウント" })
        .getAttribute("aria-current"),
    ).toBe("location");
  });
});
