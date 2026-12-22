import { useId, useRef, useState, type JSX } from "react";
import { PARTS_OF_SPEECH } from "../../../worker/src/setting-rules";
import { checkAccount, NO_PART_OF_SPEECH } from "./input-reasons";
import type { Settings } from "./settings";
import { TextField } from "./text-field";
import { useTextFields } from "./use-text-fields";

interface FormProps {
  readonly saved: Settings;
  readonly busy: boolean;
  /** Given only the part that the form is about. */
  readonly onSave: (part: Partial<Settings>) => void;
}

const SaveButton = ({ busy }: { readonly busy: boolean }): JSX.Element => (
  <button type="submit" className="secondary" disabled={busy}>
    保存
  </button>
);

export const AccountsForm = ({
  saved,
  busy,
  onSave,
}: FormProps): JSX.Element => {
  const fields = useTextFields(
    { qiitaUserId: saved.qiitaUserId, zennUsername: saved.zennUsername },
    { qiitaUserId: checkAccount, zennUsername: checkAccount },
  );
  return (
    <form
      className="row"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        const accounts = fields.submit();
        if (accounts !== undefined) {
          onSave(accounts);
        }
      }}
    >
      <TextField
        label="Qiita のユーザー ID"
        {...fields.propsOf("qiitaUserId")}
      />
      <TextField
        label="Zenn のユーザー名"
        {...fields.propsOf("zennUsername")}
      />
      <SaveButton busy={busy} />
    </form>
  );
};

export const PartsOfSpeechForm = ({
  saved,
  busy,
  onSave,
}: FormProps): JSX.Element => {
  const [chosen, setChosen] = useState(new Set(saved.includedPos));
  const [refused, setRefused] = useState(false);
  const first = useRef<HTMLInputElement>(null);
  const reasonId = useId();
  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        setRefused(chosen.size === 0);
        if (chosen.size === 0) {
          first.current?.focus();
          return;
        }
        onSave({
          includedPos: PARTS_OF_SPEECH.filter((pos) => chosen.has(pos)),
        });
      }}
    >
      <fieldset aria-describedby={refused ? reasonId : undefined}>
        <legend className="visually-hidden">数える品詞</legend>
        <div className="choices">
          {PARTS_OF_SPEECH.map((pos, index) => (
            <label key={pos} className="choice">
              <input
                ref={index === 0 ? first : undefined}
                type="checkbox"
                checked={chosen.has(pos)}
                onChange={(event) => {
                  const next = new Set(chosen);
                  if (event.target.checked) {
                    next.add(pos);
                  } else {
                    next.delete(pos);
                  }
                  setChosen(next);
                  setRefused(false);
                }}
              />
              {pos}
            </label>
          ))}
          <SaveButton busy={busy} />
        </div>
        {refused ? (
          <p id={reasonId} className="reason">
            {NO_PART_OF_SPEECH}
          </p>
        ) : null}
      </fieldset>
    </form>
  );
};
