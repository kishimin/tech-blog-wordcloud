import { useCallback, useEffect, useState } from "react";

/** `again` is true when the same `load` is asked for once more by `retry`. */
export type Load<T> = (signal: AbortSignal, again: boolean) => Promise<T>;

export type Loaded<T> =
  | { readonly status: "loading" }
  | { readonly status: "failed" }
  | { readonly status: "ready"; readonly value: T };

interface Settled<T> {
  readonly load: Load<T>;
  readonly attempt: number;
  readonly result: Loaded<T>;
}

/**
 * Reads what `load` returns, again whenever `load` changes or `retry` is called. A response
 * that arrives after another read took its place is never shown. Without a `load`, nothing
 * is read. `last` is what the same `load` returned before, kept while it is read again.
 */
export const useLoaded = <T>(
  load: Load<T> | undefined,
): Loaded<T> & {
  readonly last: T | undefined;
  readonly retry: () => void;
} => {
  const [attempt, setAttempt] = useState(0);
  const [settled, setSettled] = useState<Settled<T>>();
  useEffect(() => {
    if (load === undefined) {
      return;
    }
    const controller = new AbortController();
    const settle = (result: Loaded<T>): void => {
      if (!controller.signal.aborted) {
        setSettled({ load, attempt, result });
      }
    };
    void load(controller.signal, attempt > 0).then(
      (value) => {
        settle({ status: "ready", value });
      },
      () => {
        settle({ status: "failed" });
      },
    );
    return () => {
      controller.abort();
    };
  }, [load, attempt]);
  const current: Loaded<T> =
    settled !== undefined &&
    settled.load === load &&
    settled.attempt === attempt
      ? settled.result
      : { status: "loading" };
  const last =
    settled !== undefined &&
    settled.load === load &&
    settled.result.status === "ready"
      ? settled.result.value
      : undefined;
  const retry = useCallback(() => {
    setAttempt((previous) => previous + 1);
  }, []);
  return { ...current, last, retry };
};
