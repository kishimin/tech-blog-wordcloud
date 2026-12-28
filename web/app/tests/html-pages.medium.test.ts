// Medium: it reads the files that Vite builds the pages from.
import { access, readFile } from "node:fs/promises";
import { describe, expect, test } from "vitest";

const file = (path: string): URL => new URL(`../${path}`, import.meta.url);

describe.each([
  { path: "index.html", title: "ブログモ" },
  { path: "admin/index.html", title: "ブログモ — 管理" },
  { path: "privacy/index.html", title: "プライバシーポリシー — ブログモ" },
])("$path", ({ path, title }) => {
  test("names the app in the browser's tab", async () => {
    const html = await readFile(file(path), "utf8");

    expect(/<title>(.*)<\/title>/.exec(html)?.[1]).toBe(title);
  });

  test("has an icon for browsers and one for the home screen of iOS", async () => {
    const html = await readFile(file(path), "utf8");
    const icons = [
      ...html.matchAll(
        /<link rel="(icon|apple-touch-icon)"[^>]* href="\/([^"]+)"/g,
      ),
    ].map(([, rel, href]) => ({ rel, href: href ?? "" }));

    expect(icons.map(({ rel }) => rel)).toEqual(["icon", "apple-touch-icon"]);
    // Vite serves and copies what lies in public/ from the root of the site.
    for (const { href } of icons) {
      await expect(access(file(`public/${href}`))).resolves.toBeUndefined();
    }
  });
});
