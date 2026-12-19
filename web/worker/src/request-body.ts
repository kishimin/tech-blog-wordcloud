import type { z } from "zod";
import { readBoundedText } from "./bounded-text";
import { ApiError } from "./errors";

const invalid = (message: string): ApiError =>
  new ApiError(400, "validation_failed", message);

/** The text of a request body, or a 400 when it is longer than `limit` bytes or not UTF-8. */
export async function readText(
  request: Request,
  limit: number,
): Promise<string> {
  const read = await readBoundedText(request, limit);
  if (!read.ok) {
    throw invalid("body is too large or not UTF-8 text");
  }
  return read.text;
}

/** A small JSON body that fits `schema`, or a 400 that does not repeat what was sent. */
export async function readJson<Schema extends z.ZodType>(
  request: Request,
  schema: Schema,
  limit = SMALL_BODY_LIMIT,
): Promise<z.infer<Schema>> {
  let json: unknown;
  try {
    json = JSON.parse(await readText(request, limit));
  } catch (error) {
    throw error instanceof ApiError ? error : invalid("body is not JSON");
  }
  const parsed = schema.safeParse(json);
  if (!parsed.success) {
    const path = parsed.error.issues[0]?.path.map(String).join(".") ?? "";
    throw invalid(`${path === "" ? "body" : path} is invalid`);
  }
  return parsed.data;
}

/** The bodies of `claim` and `finish` hold one short field. */
export const SMALL_BODY_LIMIT = 16 * 1024;
