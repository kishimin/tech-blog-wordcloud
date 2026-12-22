import { readListing, readUnit } from "./public-api-shape";
import type { UnitDetail, UnitListing, UnitRef } from "./units";

export type Fetch = (
  url: string,
  init: { readonly signal: AbortSignal },
) => Promise<Response>;

export interface PublicApi {
  readonly fetchUnits: (signal: AbortSignal) => Promise<UnitListing>;
  readonly fetchUnit: (
    unit: UnitRef,
    signal: AbortSignal,
  ) => Promise<UnitDetail>;
}

const UNITS_PATH = "/api/public/units";

export const createPublicApi = (fetch: Fetch): PublicApi => {
  const read = async (path: string, signal: AbortSignal): Promise<unknown> => {
    const response = await fetch(path, { signal });
    if (!response.ok) {
      throw new Error(`the API answered ${String(response.status)}`);
    }
    return response.json();
  };
  return {
    fetchUnits: async (signal) => readListing(await read(UNITS_PATH, signal)),
    fetchUnit: async ({ type, key }, signal) =>
      readUnit(
        await read(`${UNITS_PATH}/${type}/${encodeURIComponent(key)}`, signal),
      ),
  };
};
