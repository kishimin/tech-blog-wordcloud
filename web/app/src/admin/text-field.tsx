import { useId, type JSX, type Ref } from "react";

export const TextField = ({
  label,
  value,
  reason,
  onChange,
  ref,
}: {
  readonly label: string;
  readonly value: string;
  /** Why the value was not taken. */
  readonly reason: string | undefined;
  readonly onChange: (value: string) => void;
  readonly ref?: Ref<HTMLInputElement>;
}): JSX.Element => {
  const id = useId();
  const reasonId = `${id}-reason`;
  const wrong = reason !== undefined;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        ref={ref}
        id={id}
        type="text"
        autoComplete="off"
        value={value}
        aria-invalid={wrong ? true : undefined}
        aria-describedby={wrong ? reasonId : undefined}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
      {wrong ? (
        <p id={reasonId} className="reason">
          {reason}
        </p>
      ) : null}
    </div>
  );
};
