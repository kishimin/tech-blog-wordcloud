import { describe, expect, it } from "vitest";
import { readDesignValue, readWranglerConfig } from "./support/repository";

describe("web/wrangler.jsonc", () => {
  it("names the Worker tech-blog-wordcloud", async () => {
    expect(await readWranglerConfig()).toMatchObject({
      name: "tech-blog-wordcloud",
    });
  });

  it("binds the one production database of docs/design.md 3.1", async () => {
    const database = {
      binding: await readDesignValue("3.1", "binding"),
      database_name: await readDesignValue("3.1", "database_name"),
      database_id: await readDesignValue("3.1", "database_id"),
    };
    expect(await readWranglerConfig()).toMatchObject({
      d1_databases: [database],
    });
  });

  it("is served on workers.dev and has no preview addresses", async () => {
    // Read as written: a default that changes must not open an address outside Access.
    expect(await readWranglerConfig()).toMatchObject({
      workers_dev: true,
      preview_urls: false,
    });
  });

  it("binds the built pages as ASSETS", async () => {
    expect(await readWranglerConfig()).toMatchObject({
      assets: { binding: "ASSETS", directory: "app/dist" },
    });
  });

  it("lets the Worker answer before the assets for the admin site and every API", async () => {
    // Read, not observed: a missing /api/* shows only once an asset lies below that path or
    // unknown paths are answered with a page, and then the API would silently be hidden.
    expect(await readWranglerConfig()).toMatchObject({
      assets: { run_worker_first: ["/admin", "/admin/*", "/api/*"] },
    });
  });

  it("deploys the two Access settings of docs/design.md 8 and no other variable", async () => {
    const { vars } = await readWranglerConfig();
    expect(vars).toEqual({
      ACCESS_TEAM_DOMAIN: await readDesignValue("8", "ACCESS_TEAM_DOMAIN"),
      ACCESS_AUD: await readDesignValue("8", "ACCESS_AUD"),
    });
  });
});
