import { useId, useState, type JSX } from "react";
import {
  ALREADY_THERE,
  checkListedTerm,
  checkReading,
  checkTerm,
} from "./input-reasons";
import { POS_LABELS } from "./labels";
import { Section } from "./section";
import type { Entry, EntryPos } from "./settings";
import { TextField } from "./text-field";
import type { Source } from "./use-source";
import { useTextFields } from "./use-text-fields";

const POS: readonly EntryPos[] = ["proper", "common"];

export const DictionarySection = ({
  id,
  entries,
  busy,
  onAdd,
  onRemove,
}: {
  readonly id: string;
  readonly entries: Source<readonly Entry[]>;
  readonly busy: boolean;
  /** Resolves to whether the entry was added. */
  readonly onAdd: (entry: Entry, onConflict: () => void) => Promise<boolean>;
  readonly onRemove: (surface: string) => void;
}): JSX.Element => {
  const posId = useId();
  const [pos, setPos] = useState<EntryPos>("proper");
  const fields = useTextFields(
    { surface: "", reading: "", normalizedForm: "" },
    {
      surface: checkListedTerm,
      reading: checkReading,
      normalizedForm: checkTerm,
    },
  );
  const add = async (): Promise<void> => {
    const typed = fields.submit();
    if (typed === undefined) {
      return;
    }
    const added = await onAdd({ ...typed, pos }, () => {
      fields.refuse("surface", ALREADY_THERE);
    });
    if (added) {
      fields.clear(typed);
    }
  };
  return (
    <Section
      id={id}
      title="ユーザー辞書"
      source={entries}
      after={
        <form
          className="row"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            void add();
          }}
        >
          <TextField label="表層形" {...fields.propsOf("surface")} />
          <TextField label="読み（カタカナ）" {...fields.propsOf("reading")} />
          <TextField label="正規化形" {...fields.propsOf("normalizedForm")} />
          <div className="field entry-pos">
            <label htmlFor={posId}>品詞</label>
            <select
              id={posId}
              value={pos}
              onChange={(event) => {
                setPos(event.target.value === "common" ? "common" : "proper");
              }}
            >
              {POS.map((each) => (
                <option key={each} value={each}>
                  {POS_LABELS[each]}
                </option>
              ))}
            </select>
          </div>
          <button type="submit" className="primary" disabled={busy}>
            追加
          </button>
        </form>
      }
    >
      {(listed) =>
        listed.length === 0 ? (
          <p className="empty">まだ登録がありません</p>
        ) : (
          <div className="table-frame">
            <table>
              <thead>
                <tr>
                  <th scope="col">表層形</th>
                  <th scope="col">読み</th>
                  <th scope="col">正規化形</th>
                  <th scope="col">品詞</th>
                  <th scope="col">操作</th>
                </tr>
              </thead>
              <tbody>
                {listed.map((entry) => (
                  <tr key={entry.surface}>
                    <th scope="row">{entry.surface}</th>
                    <td>{entry.reading}</td>
                    <td>{entry.normalizedForm}</td>
                    <td>{POS_LABELS[entry.pos]}</td>
                    <td>
                      <button
                        type="button"
                        className="secondary"
                        aria-label={`「${entry.surface}」を削除`}
                        disabled={busy}
                        onClick={() => {
                          onRemove(entry.surface);
                        }}
                      >
                        削除
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      }
    </Section>
  );
};
