import { useId, type JSX } from "react";
import { MAX_WORD_COUNT, MIN_WORD_COUNT } from "./word-count";

export const WordCountField = ({
  value,
  invalid,
  disabled,
  onChange,
}: {
  readonly value: string;
  readonly invalid: boolean;
  readonly disabled: boolean;
  readonly onChange: (value: string) => void;
}): JSX.Element => {
  const id = useId();
  const reason = `${id}-reason`;
  const range = `${String(MIN_WORD_COUNT)}〜${String(MAX_WORD_COUNT)}`;
  return (
    <div className="field word-count">
      <label htmlFor={id}>単語数（{range}）</label>
      <input
        id={id}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        value={value}
        disabled={disabled}
        aria-invalid={invalid ? true : undefined}
        aria-describedby={invalid ? reason : undefined}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
      {invalid ? (
        <p id={reason} className="reason">
          {range} の整数を入力してください
        </p>
      ) : null}
    </div>
  );
};
