import { describe, expect, it } from "vitest";
import { chunkByBytes } from "../src/chunks";

const sizeOf = (item: unknown): number =>
  new TextEncoder().encode(JSON.stringify(item)).length;

describe("chunkByBytes", () => {
  it("returns no chunk for no item", () => {
    expect(chunkByBytes([], 100)).toEqual([]);
  });

  it("keeps the items in order and in one chunk when they fit", () => {
    expect(chunkByBytes(["a", "b", "c"], 100)).toEqual([["a", "b", "c"]]);
  });

  it("starts a new chunk before the JSON of the chunk would pass the limit", () => {
    const items = ["aaaa", "bbbb", "cccc", "dddd", "eeee"];
    // Each item is 6 bytes as JSON, and the array adds brackets and commas.
    const limit = 2 + 6 + 1 + 6;

    const chunks = chunkByBytes(items, limit);

    expect(chunks).toEqual([["aaaa", "bbbb"], ["cccc", "dddd"], ["eeee"]]);
    for (const chunk of chunks) {
      expect(sizeOf(chunk)).toBeLessThanOrEqual(limit);
    }
  });

  it("fits a chunk exactly at the limit", () => {
    expect(chunkByBytes(["aaaa", "bbbb"], sizeOf(["aaaa", "bbbb"]))).toEqual([
      ["aaaa", "bbbb"],
    ]);
  });

  it("counts bytes and not characters", () => {
    // Each "あいう" is 9 bytes as UTF-8 plus the quotes, but only 5 characters.
    const items = ["あいう", "あいう"];

    expect(chunkByBytes(items, sizeOf(["あいう"]))).toEqual([
      ["あいう"],
      ["あいう"],
    ]);
  });

  it("puts an item that is larger than the limit in a chunk of its own", () => {
    expect(chunkByBytes(["a", "bbbbbbbbbbbb", "c"], 10)).toEqual([
      ["a"],
      ["bbbbbbbbbbbb"],
      ["c"],
    ]);
  });
});
