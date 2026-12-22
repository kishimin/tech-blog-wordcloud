/**
 * Does what Workers Builds does with this repository, on this machine only: runs the
 * documented commands in `web/`, and serves the result with the local runtime of the
 * installed wrangler. No credentials are passed on, and every proxy is a closed port.
 */
import { execFileSync, spawn } from "node:child_process";
import type { ChildProcess } from "node:child_process";
import { existsSync } from "node:fs";
import {
  chmod,
  mkdir,
  mkdtemp,
  readdir,
  readFile,
  rm,
  writeFile,
} from "node:fs/promises";
import { request } from "node:http";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { delimiter, join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { parseConfigFileTextToJson } from "typescript";

export const ROOT = fileURLToPath(new URL("..", import.meta.url));
export const WEB = join(ROOT, "web");

const ON_WINDOWS = process.platform === "win32";
const BUILD_LIMIT_MS = 180_000;
const DEPLOY_LIMIT_MS = 30_000;
const START_LIMIT_MS = 90_000;
const REQUEST_LIMIT_MS = 15_000;
const STOP_LIMIT_MS = 5_000;
const MAX_REDIRECTS = 10;

type JsonObject = Record<string, unknown>;

function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

// --- files -----------------------------------------------------------------

/** Reads a file of the repository; a missing one is named, as it is not written yet. */
export async function readRepositoryFile(path: string): Promise<string> {
  if (!existsSync(join(ROOT, path))) {
    throw new Error(`${path} does not exist`);
  }
  return readFile(join(ROOT, path), "utf8");
}

/** The settings as written: wrangler's own reader would fill in what is left out. */
export async function readWranglerConfig(): Promise<JsonObject> {
  const path = "web/wrangler.jsonc";
  const text = await readRepositoryFile(path);
  const parsed = parseConfigFileTextToJson(path, text);
  const config: unknown = parsed.config;
  if (parsed.error !== undefined || !isObject(config)) {
    throw new Error(`${path} is not a JSONC object`);
  }
  return config;
}

/** A section of docs/design.md without its subsections, such as `8` or `3.1`. */
export async function readDesignSection(number: string): Promise<string> {
  const design = await readRepositoryFile("docs/design.md");
  const section = design
    .split(/^(?=#{1,6} )/m)
    .find((part) => /^#+ ([\d.]*\d)/.exec(part)?.[1] === number);
  if (section === undefined) {
    throw new Error(`docs/design.md has no section ${number}`);
  }
  return section;
}

/** The value in the row of a two-column table of docs/design.md. */
export async function readDesignValue(
  section: string,
  name: string,
): Promise<string> {
  const row = (await readDesignSection(section))
    .split("\n")
    .map((line) => line.split("|").map((cell) => cell.trim()))
    .find((cells) => cells[1] === `\`${name}\``);
  const value = /^`(.+)`$/.exec(row?.[2] ?? "")?.[1];
  if (value === undefined) {
    throw new Error(`docs/design.md ${section} gives no value of ${name}`);
  }
  return value;
}

/** A command that the owner gives to Workers Builds (docs/design.md 8). */
async function readDocumentedCommand(label: string): Promise<string> {
  const section = await readDesignSection("8");
  const line = section.split("\n").find((text) => text.includes(`${label}:`));
  const command = /`([^`]+)`/.exec(line ?? "")?.[1];
  if (command === undefined) {
    throw new Error(`docs/design.md 8 gives no ${label}`);
  }
  return command;
}

// --- processes -------------------------------------------------------------

/**
 * This machine's environment without what would change the result: Vitest's NODE_ENV would
 * build React for development, and a credential could reach the real account.
 */
function environment(
  state: string,
  extra: Record<string, string> = {},
): Record<string, string> {
  const env: Record<string, string> = {};
  for (const [name, value] of Object.entries(process.env)) {
    if (
      value !== undefined &&
      !/^(?:CLOUDFLARE_|CF_|WRANGLER_|VITEST|NODE_ENV$|NODE_OPTIONS$|(?:HTTPS?|ALL|NO)_PROXY$)/i.test(
        name,
      )
    ) {
      // Windows spells it `Path`, and a second spelling would be passed on beside it.
      env[name.toUpperCase() === "PATH" ? "PATH" : name] = value;
    }
  }
  const closed = "http://127.0.0.1:9";
  return {
    ...env,
    CI: "1",
    CLOUDFLARE_CF_FETCH_ENABLED: "false",
    HTTP_PROXY: closed,
    HTTPS_PROXY: closed,
    NO_PROXY: "127.0.0.1,localhost",
    WRANGLER_HIDE_BANNER: "true",
    WRANGLER_SEND_METRICS: "false",
    WRANGLER_SEND_ERROR_REPORTS: "false",
    // Kept out of the home directory, which may also hold the developer's login.
    WRANGLER_CACHE_DIR: join(state, "cache"),
    WRANGLER_LOG_PATH: join(state, "logs"),
    WRANGLER_REGISTRY_PATH: join(state, "registry"),
    XDG_CONFIG_HOME: join(state, "config"),
    ...extra,
  };
}

/** Git for Windows brings a POSIX shell, but does not always put it on PATH. */
function findShell(): string {
  if (!ON_WINDOWS) {
    return "sh";
  }
  const gitCore = execFileSync("git", ["--exec-path"], { encoding: "utf8" });
  return resolve(gitCore.trim(), "../../../usr/bin/sh.exe");
}

interface StartedProcess {
  child: ChildProcess;
  output: () => string;
  /** The exit code, or null when a signal or a failed start ended it. */
  ended: Promise<number | null>;
  hasEnded: () => boolean;
}

function start(
  file: string,
  args: string[],
  env: Record<string, string>,
): StartedProcess {
  const child = spawn(file, args, {
    cwd: WEB,
    env,
    stdio: ["ignore", "pipe", "pipe"],
    // A process group of its own, so that stop() reaches the grandchildren (workerd).
    detached: !ON_WINDOWS,
    windowsHide: true,
  });
  let output = "";
  let done = false;
  const collect = (chunk: Buffer): void => {
    output += chunk.toString("utf8");
  };
  child.stdout.on("data", collect);
  child.stderr.on("data", collect);
  const ended = new Promise<number | null>((settle) => {
    child.once("error", (error) => {
      output += String(error);
      done = true;
      settle(null);
    });
    child.once("close", (code) => {
      done = true;
      settle(code);
    });
  });
  return { child, output: () => output, ended, hasEnded: () => done };
}

function signalGroup(pid: number, signal: NodeJS.Signals | 0): boolean {
  try {
    process.kill(-pid, signal);
    return true;
  } catch {
    // The whole group is gone.
    return false;
  }
}

/** Ends a process and everything it started. */
async function stop({ child, ended }: StartedProcess): Promise<void> {
  const { pid } = child;
  if (pid === undefined) {
    return;
  }
  if (ON_WINDOWS) {
    // Killing only the child would leave workerd running: Windows has no process groups.
    if (child.exitCode === null) {
      try {
        execFileSync("taskkill", ["/pid", String(pid), "/T", "/F"], {
          stdio: "ignore",
        });
      } catch {
        // It ended by itself in the meantime.
      }
    }
  } else {
    // Asked first, so that wrangler can remove its temporary files.
    const deadline = Date.now() + STOP_LIMIT_MS;
    let running = signalGroup(pid, "SIGTERM");
    while (running && Date.now() < deadline) {
      await sleep(100);
      running = signalGroup(pid, 0);
    }
    if (running) {
      signalGroup(pid, "SIGKILL");
    }
  }
  await Promise.race([ended, sleep(STOP_LIMIT_MS)]);
}

export interface CommandResult {
  code: number | null;
  output: string;
}

async function runInWeb(
  command: string,
  env: Record<string, string>,
  limitMs: number,
): Promise<CommandResult> {
  const started = start(findShell(), ["-c", command], env);
  const timer = new AbortController();
  const timedOut = sleep(limitMs, "timed out" as const, {
    signal: timer.signal,
  }).catch(() => "cancelled" as const);
  const first = await Promise.race([started.ended, timedOut]);
  timer.abort();
  if (first === "timed out") {
    await stop(started);
    throw new Error(
      `\`${command}\` did not end within ${String(limitMs)} ms\n${started.output()}`,
    );
  }
  return { code: await started.ended, output: started.output() };
}

async function withTemporaryDirectory<T>(
  work: (directory: string) => Promise<T>,
): Promise<T> {
  const directory = await mkdtemp(join(tmpdir(), "deployment-"));
  try {
    return await work(directory);
  } finally {
    await removeDirectory(directory);
  }
}

/** Windows keeps the files of a process locked for a moment after it has ended. */
async function removeDirectory(directory: string): Promise<void> {
  await rm(directory, {
    recursive: true,
    force: true,
    maxRetries: 20,
    retryDelay: 100,
  });
}

// --- building --------------------------------------------------------------

/** Runs the documented build command with nothing left of an earlier build. */
export async function buildFromScratch(): Promise<CommandResult> {
  const command = await readDocumentedCommand("ビルドコマンド");
  await removeDirectory(join(WEB, "app/dist"));
  await removeDirectory(join(WEB, "worker/dist"));
  return withTemporaryDirectory((state) =>
    runInWeb(command, environment(state), BUILD_LIMIT_MS),
  );
}

// --- deploying -------------------------------------------------------------

const FAKE_BUNX = `#!/bin/sh
printf '%s\\n' "$*" >> "$FAKE_BUNX_CALLS"
case "$*" in
  *"migrations apply"*) exit "$FAKE_MIGRATIONS_EXIT_CODE" ;;
esac
exit 0
`;

export interface DeployResult extends CommandResult {
  /** The arguments of each call of `bunx`, in order. */
  calls: string[];
}

/**
 * Runs the documented deploy command with a `bunx` that only records its calls: the real
 * one would reach Cloudflare.
 */
export async function runDeployCommand(options: {
  migrationsExitCode: number;
}): Promise<DeployResult> {
  const command = await readDocumentedCommand("デプロイコマンド");
  return withTemporaryDirectory(async (directory) => {
    const bin = join(directory, "bin");
    const calls = join(directory, "calls.log");
    await mkdir(bin);
    await writeFile(join(bin, "bunx"), FAKE_BUNX);
    await chmod(join(bin, "bunx"), 0o755);
    await writeFile(calls, "");
    const env = environment(directory);
    const result = await runInWeb(
      command,
      {
        ...env,
        PATH: `${bin}${delimiter}${env.PATH ?? ""}`,
        FAKE_BUNX_CALLS: calls.replaceAll("\\", "/"),
        FAKE_MIGRATIONS_EXIT_CODE: String(options.migrationsExitCode),
      },
      DEPLOY_LIMIT_MS,
    );
    const recorded = (await readFile(calls, "utf8")).split("\n");
    return { ...result, calls: recorded.filter((line) => line !== "") };
  });
}

// --- serving ---------------------------------------------------------------

export interface PageReply {
  status: number;
  contentType: string;
  location: string | undefined;
  body: string;
}

async function findFreePort(): Promise<number> {
  const server = createServer();
  await new Promise<void>((done, fail) => {
    server.once("error", fail);
    server.listen(0, "127.0.0.1", done);
  });
  const address = server.address();
  await new Promise((done) => server.close(done));
  if (address === null || typeof address === "string") {
    throw new Error("no free port was given");
  }
  return address.port;
}

/** The built site, served by the local runtime with the real `web/wrangler.jsonc`. */
export class LocalSite {
  readonly #server: StartedProcess;
  readonly #port: number;
  readonly #state: string;
  readonly #leftBefore: Set<string>;

  private constructor(parts: {
    server: StartedProcess;
    port: number;
    state: string;
    leftBefore: Set<string>;
  }) {
    this.#server = parts.server;
    this.#port = parts.port;
    this.#state = parts.state;
    this.#leftBefore = parts.leftBefore;
  }

  static async start(): Promise<LocalSite> {
    // Without it, wrangler would only complain that it has no entry point.
    await readRepositoryFile("web/wrangler.jsonc");
    const state = await mkdtemp(join(tmpdir(), "deployment-"));
    const leftBefore = new Set(await listWranglerTemporaries());
    const port = await findFreePort();
    const server = start(
      process.execPath,
      [
        join(WEB, "node_modules/wrangler/bin/wrangler.js"),
        "dev",
        "--local",
        "--ip=127.0.0.1",
        `--port=${String(port)}`,
        "--inspector-port=0",
        `--persist-to=${join(state, "data")}`,
        "--show-interactive-dev-session=false",
      ],
      environment(state),
    );
    const site = new LocalSite({ server, port, state, leftBefore });
    try {
      await site.#waitUntilReady();
    } catch (error) {
      await site.stop();
      throw error;
    }
    return site;
  }

  async #waitUntilReady(): Promise<void> {
    const deadline = Date.now() + START_LIMIT_MS;
    while (Date.now() < deadline && !this.#server.hasEnded()) {
      try {
        await this.get("/");
        return;
      } catch {
        await sleep(200);
      }
    }
    throw new Error(
      `the local runtime did not start serving\n${this.#server.output()}`,
    );
  }

  /**
   * Sends the path as it is. `fetch` is not used, because it parses the URL first: `//admin/`
   * would become a host name, and dot segments would be resolved.
   */
  get(path: string): Promise<PageReply> {
    return new Promise((done, fail) => {
      const sent = request(
        {
          host: "127.0.0.1",
          port: this.#port,
          path,
          agent: false,
          timeout: REQUEST_LIMIT_MS,
        },
        (response) => {
          const chunks: Buffer[] = [];
          response.on("data", (chunk: Buffer) => chunks.push(chunk));
          response.once("error", fail);
          response.once("end", () => {
            done({
              status: response.statusCode ?? 0,
              contentType: response.headers["content-type"] ?? "",
              location: response.headers.location,
              body: Buffer.concat(chunks).toString("utf8"),
            });
          });
        },
      );
      sent.once("timeout", () => {
        sent.destroy(new Error(`no reply to ${path}`));
      });
      sent.once("error", fail);
      sent.end();
    });
  }

  /** Every reply on the way, as a browser that follows the redirects gets them. */
  async follow(path: string): Promise<PageReply[]> {
    const origin = `http://127.0.0.1:${String(this.#port)}`;
    const replies: PageReply[] = [];
    let next = path;
    while (replies.length <= MAX_REDIRECTS) {
      const reply = await this.get(next);
      replies.push(reply);
      if (
        reply.status < 300 ||
        reply.status >= 400 ||
        reply.location === undefined
      ) {
        return replies;
      }
      const target = new URL(reply.location, `${origin}${next}`);
      if (target.origin !== origin) {
        // Another host is not this site, and a test must not connect to it.
        return replies;
      }
      next = `${target.pathname}${target.search}`;
    }
    throw new Error(`${path} is redirected without an end`);
  }

  async stop(): Promise<void> {
    await stop(this.#server);
    await removeDirectory(this.#state);
    // A killed wrangler leaves its bundle in web/.wrangler/tmp, which the lint would read.
    for (const directory of await listWranglerTemporaries()) {
      if (!this.#leftBefore.has(directory)) {
        await removeDirectory(directory);
      }
    }
  }
}

async function listWranglerTemporaries(): Promise<string[]> {
  const parent = join(WEB, ".wrangler/tmp");
  return existsSync(parent)
    ? (await readdir(parent)).map((name) => join(parent, name))
    : [];
}

// --- Git -------------------------------------------------------------------

/** Runs Git without the developer's own ignore file, and returns its exit code. */
export function gitExitCode(args: string[]): number | null {
  try {
    execFileSync("git", ["-c", "core.excludesFile=", ...args], {
      cwd: ROOT,
      stdio: "ignore",
    });
    return 0;
  } catch (error) {
    return error instanceof Error &&
      "status" in error &&
      typeof error.status === "number"
      ? error.status
      : null;
  }
}
