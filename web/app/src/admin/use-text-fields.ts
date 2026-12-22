import { useRef, useState, type RefObject } from "react";
import { normalizeText } from "../../../worker/src/setting-rules";

type Texts<Name extends string> = Readonly<Record<Name, string>>;
type Checks<Name extends string> = Readonly<
  Record<Name, (text: string) => string | undefined>
>;

/** The text inputs of one form, which are checked together when it is sent. */
export const useTextFields = <Name extends string>(
  initial: Texts<Name>,
  checks: Checks<Name>,
): {
  readonly propsOf: (name: Name) => {
    readonly value: string;
    readonly reason: string | undefined;
    readonly onChange: (value: string) => void;
    readonly ref: (input: HTMLInputElement | null) => void;
  };
  /** The normalized texts, or undefined when one is wrong, which then has the focus. */
  readonly submit: () => Texts<Name> | undefined;
  /** Marks one input as wrong for a reason that only the server knows. */
  readonly refuse: (name: Name, reason: string) => void;
  /** Empties the inputs, unless something was typed since `submit` gave `submitted`. */
  readonly clear: (submitted: Texts<Name>) => void;
} => {
  const [texts, setTexts] = useState(initial);
  const [reasons, setReasons] = useState<Partial<Record<Name, string>>>({});
  const inputs: RefObject<Partial<Record<Name, HTMLInputElement | null>>> =
    useRef({});
  // In the order of the checks, which is the order on the page.
  const names = Object.keys(checks) as Name[];
  return {
    propsOf: (name) => ({
      value: texts[name],
      reason: reasons[name],
      onChange: (value) => {
        setTexts((previous) => ({ ...previous, [name]: value }));
        setReasons((previous) => ({ ...previous, [name]: undefined }));
      },
      ref: (input) => {
        inputs.current[name] = input;
      },
    }),
    submit: () => {
      const normalized: Record<Name, string> = { ...texts };
      const found: Partial<Record<Name, string>> = {};
      let firstWrong: Name | undefined;
      for (const name of names) {
        normalized[name] = normalizeText(texts[name]);
        const reason = checks[name](normalized[name]);
        if (reason !== undefined) {
          found[name] = reason;
          firstWrong ??= name;
        }
      }
      setReasons(found);
      if (firstWrong !== undefined) {
        inputs.current[firstWrong]?.focus();
        return undefined;
      }
      setTexts(normalized);
      return normalized;
    },
    refuse: (name, reason) => {
      setReasons((previous) => ({ ...previous, [name]: reason }));
      inputs.current[name]?.focus();
    },
    clear: (submitted) => {
      setTexts((previous) => (previous === submitted ? initial : previous));
    },
  };
};
