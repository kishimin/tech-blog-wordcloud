import { useEffect, useState } from "react";

export type Load<T> = (signal: AbortSignal) => Promise<T>;

export type Loaded<T> =
  | { readonly status: "loading" }
  | { readonly status: "ready"; readonly value: T };

/**
 * Reads what `load` returns, again whenever `load` changes. A response that arrives after
 * another `load` took its place is never shown.
 */
export const useLoaded = <T>(load: Load<T>): Loaded<T> => {
  const [settled, setSettled] = useState<{ load: Load<T>; value: T }>();
  useEffect(() => {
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
  return settled?.load === load
    ? { status: "ready", value: settled.value }
    : { status: "loading" };
};
