import type { z } from "zod";

/** Names where the first rule was broken, and never repeats a value that was sent. */
export function issueMessage(error: z.ZodError, subject = "body"): string {
  const [issue] = error.issues;
  const path = issue?.path.map(String).join(".") ?? "";
  return `${path === "" ? subject : path}: ${issue?.code ?? "invalid"}`;
}
