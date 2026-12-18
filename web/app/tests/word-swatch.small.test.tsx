import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, test } from "vitest";
import { WordSwatch } from "../src/word-swatch";

describe("WordSwatch", () => {
  test("shows the word in the color of its rank", () => {
    const markup = renderToStaticMarkup(
      <WordSwatch word="TypeScript" rank={2} wordCount={3} />,
    );

    expect(markup).toBe(
      '<span style="color:rgb(255, 0, 255)">TypeScript</span>',
    );
  });
});
