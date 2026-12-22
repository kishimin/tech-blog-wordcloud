// @vitest-environment happy-dom
import { act, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";

const wordCloud = vi.hoisted(() => Object.assign(vi.fn(), { stop: vi.fn() }));
// The real library draws on import, and the DOM here has no canvas to draw on.
vi.mock("wordcloud", () => ({ default: wordCloud }));

const unit = { type: "all", key: "all", label: "全記事" };
const responses: Record<string, unknown> = {
  "/api/public/units": { analyzedAt: null, units: [unit] },
  "/api/public/units/all/all": {
    ...unit,
    stats: { articleCount: 1, totalTokens: 1, distinctTokens: 1 },
    words: [["設計", 1]],
  },
};

afterEach(() => {
  vi.unstubAllGlobals();
  document.body.replaceChildren();
});

describe("the entry of the app", () => {
  test("shows the page with the public API, the fonts and the library", async () => {
    const load = vi.fn(() => Promise.resolve([]));
    Object.defineProperty(document, "fonts", {
      configurable: true,
      value: { load },
    });
    const fetch = vi.fn((url: string) =>
      Promise.resolve(Response.json(responses[url])),
    );
    vi.stubGlobal("fetch", fetch);
    const root = document.createElement("div");
    root.id = "root";
    document.body.append(root);

    await act(() => import("../src/main"));

    await vi.waitFor(() => {
      expect(wordCloud).toHaveBeenCalled();
    });
    expect(wordCloud.mock.calls[0]?.[0]).toBe(screen.getByRole("img"));
    expect(root.contains(screen.getByRole("img"))).toBe(true);
    expect(load).toHaveBeenCalledWith('700 120px "Noto Sans JP"', "設計mＷ");
    expect(fetch).toHaveBeenCalledWith("/api/public/units", expect.anything());
  });
});
