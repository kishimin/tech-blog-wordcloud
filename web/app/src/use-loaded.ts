import { useEffect, useState } from "react";

export type Load<T> = (signal: AbortSignal) => Promise<T>;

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
 * is read.
 */
export const useLoaded = <T>(
  load: Load<T> | undefined,
): Loaded<T> & { readonly retry: () => void } => {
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
    void load(controller.signal).then(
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
  return {
    ...current,
    retry: () => {
      setAttempt((previous) => previous + 1);
    },
  };
};
