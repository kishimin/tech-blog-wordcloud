import { describe, expect, it } from "vitest";
import { z } from "zod";
import { issueMessage } from "../src/issue-message";

function messageOf(
  schema: z.ZodType,
  value: unknown,
  subject?: string,
): string {
  const { error } = schema.safeParse(value);
  if (error === undefined) {
    throw new Error("the value fits the schema");
  }
  return issueMessage(error, subject);
}

describe("issueMessage", () => {
  it("names the place of the broken rule", () => {
    const schema = z.object({ units: z.array(z.object({ key: z.string() })) });

    expect(messageOf(schema, { units: [{ key: "a" }, { key: 1 }] })).toBe(
      "units.1.key: invalid_type",
    );
  });

  it("names the subject when the value as a whole is wrong", () => {
    expect(messageOf(z.string(), 1)).toBe("body: invalid_type");
    expect(messageOf(z.string(), 1, "article")).toBe("article: invalid_type");
  });

  it("gives the reason of a check of this project", () => {
    const schema = z.object({
      word: z.string().refine((word) => word !== "", "must not be empty"),
    });

    expect(messageOf(schema, { word: "" })).toBe("word: must not be empty");
  });

  it("does not repeat what was sent", () => {
    const schema = z.strictObject({});

    expect(messageOf(schema, { "sent-by-someone": 1 })).toBe(
      "body: unrecognized_keys",
    );
  });

  it("says invalid when it is told nothing", () => {
    expect(issueMessage(new z.ZodError([]))).toBe("body: invalid");
  });
});
