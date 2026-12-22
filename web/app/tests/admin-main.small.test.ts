// @vitest-environment happy-dom
import { act, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";

const answers: Record<string, unknown> = {
  "/api/admin/settings": {
    qiitaUserId: "kakuu-user",
    zennUsername: "",
    includedPos: ["名詞"],
  },
  "/api/admin/excluded-words": { words: [] },
  "/api/admin/user-dictionary": { entries: [] },
  "/api/admin/analysis": { runs: [] },
};

afterEach(() => {
  vi.unstubAllGlobals();
  document.body.replaceChildren();
});

describe("the entry of the admin site", () => {
  test("shows the site with the admin API", async () => {
    const fetch = vi.fn((url: string) =>
      Promise.resolve(Response.json(answers[url])),
    );
    vi.stubGlobal("fetch", fetch);
    const root = document.createElement("div");
    root.id = "root";
    document.body.append(root);

    await act(() => import("../src/admin/main"));

    const account = await screen.findByRole<HTMLInputElement>("textbox", {
      name: "Qiita のユーザー ID",
    });
    expect(account.value).toBe("kakuu-user");
    expect(root.contains(account)).toBe(true);
    expect(new Set(fetch.mock.calls.map(([url]) => url))).toEqual(
      new Set(Object.keys(answers)),
    );
  });
});
