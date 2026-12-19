const encoder = new TextEncoder();

/** The bytes of `[]`, which every chunk's JSON has around its items. */
const BRACKET_BYTES = 2;

/**
 * Splits items in order so that the JSON array of each chunk is at most `limit` bytes. An item
 * larger than `limit` gets a chunk of its own, because it cannot be split.
 */
export function chunkByBytes<T>(items: readonly T[], limit: number): T[][] {
  const chunks: T[][] = [];
  let current: T[] = [];
  let size = BRACKET_BYTES;
  for (const item of items) {
    const itemBytes = encoder.encode(JSON.stringify(item)).length;
    // Every item after the first adds a comma.
    const added = itemBytes + (current.length === 0 ? 0 : 1);
    if (current.length > 0 && size + added > limit) {
      chunks.push(current);
      current = [];
      size = BRACKET_BYTES;
    }
    size += itemBytes + (current.length === 0 ? 0 : 1);
    current.push(item);
  }
  if (current.length > 0) {
    chunks.push(current);
  }
  return chunks;
}
