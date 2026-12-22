import { useEffect, useState } from "react";

export type Load<T> = (signal: AbortSignal) => Promise<T>;

export type Loaded<T> =
  | { readonly status: "loading" }
  | { readonly status: "ready"; readonly value: T };

/**
 * Reads what `load` returns, again whenever `load` changes. A response that arrives after
 * another `load` took its place is never shown. Without a `load`, nothing is read.
 */
export const useLoaded = <T>(load: Load<T> | undefined): Loaded<T> => {
  const [settled, setSettled] = useState<{ load: Load<T>; value: T }>();
  useEffect(() => {
    if (load === undefined) {
      return;
    }
    const controller = new AbortController();
    void load(controller.signal).then((value) => {
      if (!controller.signal.aborted) {
        setSettled({ load, value });
      }
    });
    return () => {
      controller.abort();
    };
  }, [load]);
  return settled !== undefined && settled.load === load
    ? { status: "ready", value: settled.value }
    : { status: "loading" };
};
