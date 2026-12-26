/** Reads the files of this repository as they are written, without running anything. */
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseConfigFileTextToJson } from "typescript";

export const ROOT = fileURLToPath(new URL("../../../..", import.meta.url));

export const readRepositoryFile = (path: string): Promise<string> =>
  readFile(join(ROOT, path), "utf8");

type JsonObject = Record<string, unknown>;

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The settings as written: wrangler's own reader would fill in what is left out. */
export async function readWranglerConfig(): Promise<JsonObject> {
  const path = "web/wrangler.jsonc";
  const parsed: { config?: unknown; error?: unknown } =
    parseConfigFileTextToJson(path, await readRepositoryFile(path));
  if (parsed.error !== undefined || !isObject(parsed.config)) {
    throw new Error(`${path} is not a JSONC object`);
  }
  return parsed.config;
}

/** The value in the row of a two-column table in a section of docs/design.md, such as `3.1`. */
export async function readDesignValue(
  section: string,
  name: string,
): Promise<string> {
  const design = await readRepositoryFile("docs/design.md");
  const row = design
    .split(/^(?=#{1,6} )/m)
    .find((part) => /^#+ ([\d.]*\d)/.exec(part)?.[1] === section)
    ?.split("\n")
    .map((line) => line.split("|").map((cell) => cell.trim()))
    .find((cells) => cells[1] === `\`${name}\``);
  const value = /^`(.+)`$/.exec(row?.[2] ?? "")?.[1];
  if (value === undefined) {
    throw new Error(`docs/design.md ${section} gives no value of ${name}`);
  }
  return value;
}

/** Whether Git ignores the path, by the rules of this repository and not the developer's own. */
export function isIgnoredByGit(path: string, ...options: string[]): boolean {
  try {
    execFileSync(
      "git",
      ["-c", "core.excludesFile=", "check-ignore", "--quiet", ...options, path],
      { cwd: ROOT, stdio: "ignore" },
    );
    return true;
  } catch (error) {
    // 1 is Git's "not ignored"; anything else is a failure of Git itself.
    if (error instanceof Error && "status" in error && error.status === 1) {
      return false;
    }
    throw error;
  }
}
