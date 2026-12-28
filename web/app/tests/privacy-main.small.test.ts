// @vitest-environment happy-dom
import { act, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

const startAnalytics = vi.hoisted(() => vi.fn());
vi.mock("../src/analytics", () => ({ startAnalytics }));

afterEach(() => {
  document.body.replaceChildren();
});

test("the entry of the privacy policy shows and measures it", async () => {
  const root = document.createElement("div");
  root.id = "root";
  document.body.append(root);

  await act(() => import("../src/privacy/main"));

  expect(root.contains(screen.getByRole("heading", { level: 1 }))).toBe(true);
  expect(startAnalytics.mock.calls).toEqual([[window]]);
});
