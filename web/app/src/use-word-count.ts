import { useState } from "react";
import { parseWordCount } from "./word-count";

/**
 * The word count as typed, and the last valid one, which the picture, the URL and the saved
 * name keep while what is typed is wrong.
 */
export const useWordCount = (initial: number) => {
  const [count, setCount] = useState({
    typed: String(initial),
    valid: initial,
  });
  return {
    typed: count.typed,
    valid: count.valid,
    invalid: parseWordCount(count.typed) === undefined,
    type: (typed: string): void => {
      setCount((previous) => ({
        typed,
        valid: parseWordCount(typed) ?? previous.valid,
      }));
    },
  };
};
