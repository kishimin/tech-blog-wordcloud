import type { z } from "zod";

/** Names where the first rule was broken, and never repeats a value that was sent. */
export function issueMessage(error: z.ZodError, subject = "body"): string {
  const [issue] = error.issues;
  const path = issue?.path.map(String).join(".") ?? "";
  // Only the wording of this project's own checks is known to hold no value.
  const reason = issue?.code === "custom" ? issue.message : issue?.code;
  return `${path === "" ? subject : path}: ${reason ?? "invalid"}`;
}
