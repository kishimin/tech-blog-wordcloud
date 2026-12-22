// @vitest-environment happy-dom
import { screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import { button, click, renderPage, type } from "./support/page";

const toggle = () => button("語と頻度の表を表示");
const cells = () =>
  screen
    .getAllByRole("row")
    .map((row) => Array.from(row.children, (cell) => cell.textContent));

describe("the table of words and frequencies", () => {
  test("is closed at first", async () => {
    await renderPage();

    expect(toggle().getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("table")).toBeNull();
  });

  test("lists the drawn words with their grouped frequencies", async () => {
    await renderPage();
    await type(screen.getByRole("textbox"), "2");

    await click(toggle());

    expect(cells()).toStrictEqual([
      ["語", "頻度"],
      ["all-0", "2,000"],
      ["all-1", "1,999"],
    ]);
    expect(
      screen.getAllByRole("columnheader").map((each) => each.textContent),
    ).toStrictEqual(["語", "頻度"]);
  });

  test("closes again, and tells which of the two it is", async () => {
    await renderPage();
    await click(toggle());
    const hide = button("語と頻度の表を隠す");
    expect(hide.getAttribute("aria-expanded")).toBe("true");
    expect(
      document.getElementById(hide.getAttribute("aria-controls") ?? ""),
    ).not.toBeNull();

    await click(hide);

    expect(screen.queryByRole("table")).toBeNull();
    expect(toggle().getAttribute("aria-expanded")).toBe("false");
  });

  test("stays open when another unit is chosen", async () => {
    await renderPage();
    await click(toggle());

    await click(screen.getByRole("tab", { name: "年" }));

    expect(cells()[1]).toStrictEqual(["2026-0", "2,000"]);
  });
});
