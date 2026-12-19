import { describe, expect, it } from "vitest";
import { readBoundedText } from "../src/bounded-text";

function streamOf(...chunks: Uint8Array[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(chunk);
      }
      controller.close();
    },
  });
}

const encode = (text: string): Uint8Array => new TextEncoder().encode(text);

function requestOf(
  body: ReadableStream<Uint8Array> | string | null,
  headers: Record<string, string> = {},
): Request {
  return new Request("https://example.com/", {
    method: "PUT",
    body,
    headers,
    // Node needs this to send a stream.
    ...(typeof body === "object" && body !== null ? { duplex: "half" } : {}),
  });
}

describe("readBoundedText", () => {
  it("returns the text of a body within the limit", async () => {
    expect(await readBoundedText(requestOf("あいう"), 100)).toEqual({
      ok: true,
      text: "あいう",
    });
  });

  it("accepts a body of exactly the limit and refuses one byte more", async () => {
    expect(await readBoundedText(requestOf("abcd"), 4)).toEqual({
      ok: true,
      text: "abcd",
    });
    expect(await readBoundedText(requestOf("abcde"), 4)).toEqual({ ok: false });
  });

  it("counts bytes, not characters", async () => {
    expect(await readBoundedText(requestOf("あ"), 2)).toEqual({ ok: false });
    expect(await readBoundedText(requestOf("あ"), 3)).toEqual({
      ok: true,
      text: "あ",
    });
  });

  it("refuses by the bytes it reads when Content-Length understates the body", async () => {
    const request = requestOf(streamOf(encode("abc"), encode("def")), {
      "Content-Length": "2",
    });

    expect(await readBoundedText(request, 4)).toEqual({ ok: false });
  });

  it("refuses a Content-Length over the limit without reading the body", async () => {
    let pulled = false;
    const body = new ReadableStream<Uint8Array>({
      pull() {
        pulled = true;
      },
    });

    const request = requestOf(body, { "Content-Length": "5" });
    // Building a Request may prime its stream.
    await new Promise((resolve) => setTimeout(resolve, 0));
    pulled = false;

    const read = await readBoundedText(request, 4);

    expect(read).toEqual({ ok: false });
    expect(pulled).toBe(false);
  });

  it("stops reading a body that never ends", async () => {
    let chunks = 0;
    const body = new ReadableStream<Uint8Array>({
      pull(controller) {
        chunks += 1;
        controller.enqueue(encode("abcd"));
      },
    });

    expect(await readBoundedText(requestOf(body), 10)).toEqual({ ok: false });
    expect(chunks).toBeLessThan(10);
  });

  it("joins a multi-byte character split between chunks", async () => {
    const bytes = encode("あ");
    const request = requestOf(streamOf(bytes.slice(0, 1), bytes.slice(1)));

    expect(await readBoundedText(request, 10)).toEqual({
      ok: true,
      text: "あ",
    });
  });

  it("refuses bytes that are not UTF-8", async () => {
    const request = requestOf(streamOf(new Uint8Array([0xff, 0xfe])));

    expect(await readBoundedText(request, 10)).toEqual({ ok: false });
  });

  it("reads a request with no body as an empty text", async () => {
    expect(await readBoundedText(requestOf(null), 10)).toEqual({
      ok: true,
      text: "",
    });
  });
});
