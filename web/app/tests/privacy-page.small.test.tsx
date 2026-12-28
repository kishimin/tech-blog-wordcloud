// @vitest-environment happy-dom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test } from "vitest";
import { PrivacyPage } from "../src/privacy/privacy-page";

const textOf = (name: string): string =>
  screen.getByRole("region", { name }).textContent;

beforeEach(() => {
  render(<PrivacyPage />);
});

afterEach(cleanup);

describe("the privacy policy", () => {
  test("is named by its heading and leads back to the viewing page", () => {
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "プライバシーポリシー",
    );
    expect(
      screen.getByRole("link", { name: "ブログモに戻る" }).getAttribute("href"),
    ).toBe("/");
  });

  test("tells what Google Analytics gets, its cookies and how to refuse", () => {
    const text = textOf("2. アクセス解析");

    expect(text).toContain("Google Analytics");
    expect(text).toContain("Cookie");
    expect(text).toContain("欧州経済領域（EEA）、英国、スイス");
    // Google is still asked without cookies, so blocking them is no way to refuse.
    expect(text).toContain("Cookieは保存されませんが、計測は止まりません");
    expect(
      screen
        .getByRole("link", { name: "Google Analytics オプトアウト アドオン" })
        .getAttribute("href"),
    ).toBe("https://tools.google.com/dlpage/gaoptout?hl=ja");
  });

  test("tells what the contact form asks for and that there is no reply", () => {
    const text = textOf("3. お問い合わせ");

    expect(text).toContain("お名前（ニックネーム可）");
    expect(text).toContain("メールアドレスは集めない");
  });

  test("ends with the same links as the viewing page", () => {
    const footer = within(screen.getByRole("contentinfo"));

    expect(
      footer.getAllByRole("link").map((link) => link.getAttribute("href")),
    ).toEqual([
      "https://docs.google.com/forms/d/e/1FAIpQLSfaUM5kkUBPSXUQyr6fJBFEQXAtLbQFQfGyRqPDGhfSDuvN8Q/viewform",
      "/privacy/",
    ]);
  });
});
