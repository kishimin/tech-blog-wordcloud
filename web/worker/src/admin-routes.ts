import { Hono } from "hono";
import { z } from "zod";
import { accessAuth, sameOriginChanges } from "./access";
import { loadAnalysisConfig } from "./analysis-config";
import { ApiError, jsonResponse, notFound } from "./errors";
import { readJson } from "./request-body";
import {
  isAccount,
  isPathStep,
  isReading,
  isTerm,
  normalizeText,
  PARTS_OF_SPEECH,
} from "./setting-rules";
import {
  addDictionaryEntry,
  addExcludedWord,
  listExcludedWords,
  listRuns,
  removeFrom,
  requestAnalysis,
  saveSettings,
} from "./settings-store";
import { startAnalysis } from "./start-analysis";
import type { AppEnv, AppOptions } from "./types";

const text = z.string().transform(normalizeText);
const account = text.refine(
  isAccount,
  "must be up to 40 letters of A-Z a-z 0-9 _ -",
);
const term = text.refine(isTerm, "must be 1 to 50 characters");
const listedTerm = term.refine(
  (value) => !isPathStep(value),
  "must be neither . nor ..",
);

const settingsBody = z.object({
  qiitaUserId: account,
  zennUsername: account,
  includedPos: z.array(z.enum(PARTS_OF_SPEECH)).min(1),
});
const wordBody = z.object({ word: listedTerm });
const entryBody = z.object({
  surface: listedTerm,
  reading: text.refine(isReading, "must be 1 to 100 katakana"),
  normalizedForm: term,
  pos: z.enum(["proper", "common"]),
});

const requested = (status: number): Response =>
  jsonResponse({ analysis: { requested: true } }, status);

const alreadyListed = (): ApiError =>
  new ApiError(409, "conflict", "already registered");

/** `/api/admin`: only the owner calls it, through Cloudflare Access. */
export function adminRoutes(options: AppOptions): Hono<AppEnv> {
  const { now, send } = options;
  const routes = new Hono<AppEnv>();
  routes.use("*", async (c, next) => {
    await next();
    c.res.headers.set("Cache-Control", "no-store");
  });
  routes.use("*", accessAuth(options), sameOriginChanges);
  // Every change that succeeds has also asked for an analysis.
  routes.use("*", async (c, next) => {
    await next();
    if (c.req.method !== "GET" && c.res.ok) {
      await startAnalysis(c.env, send);
    }
  });

  routes.get("/settings", async (c) => {
    const { qiitaUserId, zennUsername, includedPos } = await loadAnalysisConfig(
      c.env.DB,
    );
    return jsonResponse({
      qiitaUserId,
      zennUsername,
      includedPos: PARTS_OF_SPEECH.filter((pos) => includedPos.includes(pos)),
    });
  });
  routes.put("/settings", async (c) => {
    await saveSettings(
      c.env.DB,
      await readJson(c.req.raw, settingsBody),
      now(),
    );
    return requested(200);
  });

  routes.get("/excluded-words", async (c) =>
    jsonResponse({ words: await listExcludedWords(c.env.DB) }),
  );
  routes.post("/excluded-words", async (c) => {
    const { word } = await readJson(c.req.raw, wordBody);
    if (!(await addExcludedWord(c.env.DB, word, now()))) {
      throw alreadyListed();
    }
    return requested(201);
  });
  routes.delete("/excluded-words/:word", async (c) => {
    const word = c.req.param("word");
    if (!(await removeFrom(c.env.DB, "excluded_words", word, now()))) {
      throw notFound();
    }
    return requested(200);
  });

  routes.get("/user-dictionary", async (c) => {
    const { userDictionary } = await loadAnalysisConfig(c.env.DB);
    return jsonResponse({ entries: userDictionary });
  });
  routes.post("/user-dictionary", async (c) => {
    const entry = await readJson(c.req.raw, entryBody);
    if (!(await addDictionaryEntry(c.env.DB, entry, now()))) {
      throw alreadyListed();
    }
    return requested(201);
  });
  routes.delete("/user-dictionary/:surface", async (c) => {
    const surface = c.req.param("surface");
    if (!(await removeFrom(c.env.DB, "user_dictionary", surface, now()))) {
      throw notFound();
    }
    return requested(200);
  });

  routes.get("/analysis", async (c) =>
    jsonResponse({ runs: await listRuns(c.env.DB) }),
  );
  routes.post("/analysis", async (c) => {
    await requestAnalysis(c.env.DB, now());
    return requested(202);
  });
  return routes;
}
