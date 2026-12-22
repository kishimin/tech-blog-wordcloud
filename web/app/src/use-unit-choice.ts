import { useMemo, useState } from "react";
import type { PublicApi } from "./public-api";
import { ALL_UNIT, type ListedUnit, type UnitRef } from "./units";
import { useLoaded } from "./use-loaded";

const findUnit = (
  units: readonly ListedUnit[],
  { type, key }: UnitRef,
): ListedUnit | undefined =>
  units.find((unit) => unit.type === type && unit.key === key);

/** The list of units, the one of them to show, and what the API holds of it. */
export const useUnitChoice = (api: PublicApi, initial: UnitRef) => {
  const listing = useLoaded(api.fetchUnits);
  // The list from before stays on the screen while it is read again.
  const known = listing.status === "ready" ? listing.value : listing.last;
  const units = known?.units ?? [];
  const [requested, choose] = useState<UnitRef>(initial);
  // All articles when the requested unit is not listed. The first unit covers the days on
  // which the API has no unit of all articles (docs/design.md 3.3).
  const selected =
    findUnit(units, requested) ?? findUnit(units, ALL_UNIT) ?? units[0];
  // Not from a list that is being read again, which may no longer have the unit. The unit
  // is read once the new list is here.
  const readable = listing.status === "ready" ? selected : undefined;
  const loadUnit = useMemo(
    () =>
      readable === undefined
        ? undefined
        : (signal: AbortSignal) => api.fetchUnit(readable, signal),
    [api, readable],
  );
  const unit = useLoaded(loadUnit);
  return { listing, known, units, selected, choose, unit };
};
