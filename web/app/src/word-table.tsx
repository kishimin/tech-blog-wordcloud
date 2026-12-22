import { useId, useState, type JSX } from "react";
import type { Word } from "./units";

/**
 * The drawn words as text. Stays on the page without words, so that it is still open when
 * those of the next unit arrive.
 */
export const WordTable = ({
  words,
}: {
  readonly words: readonly Word[] | undefined;
}): JSX.Element => {
  const id = useId();
  const [open, setOpen] = useState(false);
  return (
    <div className="words">
      {words === undefined ? null : (
        <button
          type="button"
          className="disclosure"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => {
            setOpen(!open);
          }}
        >
          <span aria-hidden="true">{open ? "▾" : "▸"} </span>
          {open ? "語と頻度の表を隠す" : "語と頻度の表を表示"}
        </button>
      )}
      <div id={id}>
        {open && words !== undefined ? (
          <table aria-label="語と頻度">
            <thead>
              <tr>
                <th scope="col">語</th>
                <th scope="col">頻度</th>
              </tr>
            </thead>
            <tbody>
              {words.map(([word, frequency]) => (
                <tr key={word}>
                  <th scope="row">{word}</th>
                  <td>{frequency.toLocaleString("en-US")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </div>
    </div>
  );
};
