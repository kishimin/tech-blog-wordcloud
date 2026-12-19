export type BoundedText = { ok: true; text: string } | { ok: false };

const REFUSED: BoundedText = { ok: false };

/**
 * Reads a request body as UTF-8 text, refusing one longer than `limit` bytes. Content-Length
 * only saves reading; the limit is kept by counting what is read, because a sender can lie.
 */
export async function readBoundedText(
  request: Request,
  limit: number,
): Promise<BoundedText> {
  const declared = Number(request.headers.get("Content-Length"));
  if (declared > limit) {
    return REFUSED;
  }
  if (request.body === null) {
    return { ok: true, text: "" };
  }
  const reader = request.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let received = 0;
  let text = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) {
        return { ok: true, text: text + decoder.decode() };
      }
      received += value.byteLength;
      if (received > limit) {
        await reader.cancel();
        return REFUSED;
      }
      text += decoder.decode(value, { stream: true });
    }
  } catch {
    // Bytes that are not UTF-8.
    return REFUSED;
  }
}
