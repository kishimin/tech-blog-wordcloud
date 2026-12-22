import type { JSX } from "react";
import { ALREADY_THERE, checkListedTerm } from "./input-reasons";
import { Section } from "./section";
import { TextField } from "./text-field";
import type { Source } from "./use-source";
import { useTextFields } from "./use-text-fields";

export const WordsSection = ({
  id,
  words,
  busy,
  onAdd,
  onRemove,
}: {
  readonly id: string;
  readonly words: Source<readonly string[]>;
  readonly busy: boolean;
  /** Resolves to whether the word was added. */
  readonly onAdd: (word: string, onConflict: () => void) => Promise<boolean>;
  readonly onRemove: (word: string) => void;
}): JSX.Element => {
  const fields = useTextFields({ word: "" }, { word: checkListedTerm });
  const add = async (): Promise<void> => {
    const typed = fields.submit();
    if (typed === undefined) {
      return;
    }
    const added = await onAdd(typed.word, () => {
      fields.refuse("word", ALREADY_THERE);
    });
    if (added) {
      fields.clear(typed);
    }
  };
  return (
    <Section
      id={id}
      title="除外語"
      source={words}
      before={
        <form
          className="row"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            void add();
          }}
        >
          <TextField label="語" {...fields.propsOf("word")} />
          <button type="submit" className="secondary" disabled={busy}>
            追加
          </button>
        </form>
      }
    >
      {(listed) =>
        listed.length === 0 ? (
          <p className="empty">まだ登録がありません</p>
        ) : (
          <ul className="chips">
            {listed.map((word) => (
              <li key={word}>
                {word}
                <button
                  type="button"
                  aria-label={`「${word}」を削除`}
                  disabled={busy}
                  onClick={() => {
                    onRemove(word);
                  }}
                >
                  ✕
                </button>
              </li>
            ))}
          </ul>
        )
      }
    </Section>
  );
};
