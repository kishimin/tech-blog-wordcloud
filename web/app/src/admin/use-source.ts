import { useState } from "react";
import { useLoaded, type Load } from "../use-loaded";

export interface Source<T> {
  /** What was read last, also after a later attempt failed. */
  readonly value: T | undefined;
  /** Whether the last attempt that ended was a failure. */
  readonly failed: boolean;
  readonly loading: boolean;
  readonly retry: () => void;
}

/**
 * Reads what `load` returns. Neither a new attempt nor its failure takes away what is shown,
 * because the runs are read again every 30 seconds while the owner works on the page.
 */
export const useSource = <T>(load: Load<T>): Source<T> => {
  const read = useLoaded(load);
  const [kept, setKept] = useState<Pick<Source<T>, "value" | "failed">>({
    value: undefined,
    failed: false,
  });
  let now = kept;
  if (read.status === "ready" && (kept.failed || kept.value !== read.value)) {
    now = { value: read.value, failed: false };
  } else if (read.status === "failed" && !kept.failed) {
    now = { value: kept.value, failed: true };
  }
  if (now !== kept) {
    setKept(now);
  }
  return { ...now, loading: read.status === "loading", retry: read.retry };
};
