/**
 * A throwaway local D1 database (Miniflare) with the migrations of web/migrations applied.
 * Nothing here connects to an external service.
 */
import { readdir, readFile } from "node:fs/promises";
import { Miniflare } from "miniflare";

export type Database = Awaited<ReturnType<Miniflare["getD1Database"]>>;

const MIGRATIONS = new URL("../../../migrations/", import.meta.url);
const DATABASES_PER_SERVER = 50;

/** The migrations are written one statement per `;` at a line end, and D1 prepares one at a time. */
function splitStatements(sql: string): string[] {
  return sql
    .split(/;[ \t]*(?:\r?\n|$)/)
    .map((text) => text.trim())
    .filter((text) => text !== "");
}

async function applyMigrations(db: Database): Promise<void> {
  const names = (await readdir(MIGRATIONS)).filter((name) =>
    name.endsWith(".sql"),
  );
  for (const name of names.toSorted()) {
    const sql = await readFile(new URL(name, MIGRATIONS), "utf8");
    await db.batch(splitStatements(sql).map((text) => db.prepare(text)));
  }
}

/** Hands out a migrated database of its own to each test of a file. */
export class DatabasePool {
  #server: Miniflare | undefined;
  #used = 0;

  async fresh(): Promise<Database> {
    if (this.#used === DATABASES_PER_SERVER) {
      await this.dispose();
    }
    this.#server ??= new Miniflare({
      workers: [
        {
          config: {
            name: "worker-tests",
            compatibilityDate: "2026-12-01",
            manifest: {
              mainModule: "index.js",
              modules: {
                "index.js": { type: "esm", contents: "export default {}" },
              },
            },
            env: Object.fromEntries(
              Array.from({ length: DATABASES_PER_SERVER }, (_, index) => {
                const id = `DB${String(index)}`;
                return [id, { type: "d1" as const, id }];
              }),
            ),
          },
        },
      ],
    });
    const db = await this.#server.getD1Database(`DB${String(this.#used)}`);
    this.#used += 1;
    await applyMigrations(db);
    return db;
  }

  async dispose(): Promise<void> {
    await this.#server?.dispose();
    this.#server = undefined;
    this.#used = 0;
  }
}
