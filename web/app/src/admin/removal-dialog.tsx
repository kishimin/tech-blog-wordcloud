import { useEffect, useId, useRef, type JSX } from "react";

const REMOVE = "remove";

/** Asks before a removal. It is open as long as it is rendered. */
export const RemovalDialog = ({
  name,
  onAnswer,
}: {
  readonly name: string;
  readonly onAnswer: (remove: boolean) => void;
}): JSX.Element => {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  // Always closed before it goes away: closing gives the focus back to the button behind it.
  const close = (answer: string): void => {
    dialog.current?.close(answer);
  };
  return (
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onClose={(event) => {
        onAnswer(event.currentTarget.returnValue === REMOVE);
      }}
    >
      <h2 id={titleId}>「{name}」を削除しますか</h2>
      <p>削除すると、次の解析から使われなくなります。</p>
      <div className="dialog-buttons">
        {/* First, because a dialog gives the focus to its first button. */}
        <button
          type="button"
          className="secondary"
          onClick={() => {
            close("");
          }}
        >
          キャンセル
        </button>
        <button
          type="button"
          className="danger"
          onClick={() => {
            close(REMOVE);
          }}
        >
          削除する
        </button>
      </div>
    </dialog>
  );
};
