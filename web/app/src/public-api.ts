import { readListing, readUnit } from "./public-api-shape";
import type { UnitDetail, UnitListing, UnitRef } from "./units";

export type Fetch = (
  url: string,
  init: {
    readonly signal: AbortSignal;
    readonly cache: "default" | "no-cache";
  },
) => Promise<Response>;

export interface PublicApi {
  /** `again` asks the server, so that a cached list is not handed out once more. */
  readonly fetchUnits: (
    signal: AbortSignal,
    again: boolean,
  ) => Promise<UnitListing>;
  readonly fetchUnit: (
    unit: UnitRef,
    signal: AbortSignal,
  ) => Promise<UnitDetail>;
}

const UNITS_PATH = "/api/public/units";

export const createPublicApi = (fetch: Fetch): PublicApi => {
  const read = async (
    path: string,
    signal: AbortSignal,
    cache: "default" | "no-cache" = "default",
  ): Promise<unknown> => {
    const response = await fetch(path, { signal, cache });
    if (!response.ok) {
      throw new Error(`the API answered ${String(response.status)}`);
    }
    return response.json();
  };
  return {
    fetchUnits: async (signal, again) =>
      readListing(
        await read(UNITS_PATH, signal, again ? "no-cache" : "default"),
      ),
    fetchUnit: async ({ type, key }, signal) =>
      readUnit(
        await read(`${UNITS_PATH}/${type}/${encodeURIComponent(key)}`, signal),
      ),
  };
};
