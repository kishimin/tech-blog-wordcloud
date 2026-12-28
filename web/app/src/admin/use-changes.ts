import { useEffect, useRef, useState } from "react";
import { AdminApiError, type FailureKind } from "./admin-api";

export interface Notice {
  readonly ok: boolean;
  readonly text: string;
  /** Whether the analysis that the change asked for has not been seen to end. */
  readonly awaited: boolean;
}

export interface Change {
  readonly send: () => Promise<void>;
  /** Shown when it is made. */
  readonly done: string;
  /** Shown before the reason when it is not. */
  readonly failed: string;
  /** Takes the place of the message when the same item is already there. */
  readonly onConflict?: () => void;
}

/** Resolves to whether the change was made. */
export type MakeChange = (change: Change) => Promise<boolean>;

const REASONS: Readonly<Record<FailureKind, string>> = {
  invalid: "入力の内容を確かめてください",
  expired: "ログインの期限が切れました。ページを読み込み直してください",
  missing: "すでに削除されています",
  conflict: "サーバーでエラーが起きました",
  server: "サーバーでエラーが起きました",
  unreachable: "通信できませんでした",
};

/**
 * Makes one change at a time, and keeps what to tell about the last one. The buttons are
 * disabled meanwhile, which takes the focus from the one that was pressed, so it is given back.
 */
export const useChanges = (
  onDone: () => void,
): {
  readonly busy: boolean;
  readonly notice: Notice | undefined;
  readonly make: MakeChange;
  /** Puts the result of the awaited analysis in the place of the notice. */
  readonly conclude: (ok: boolean, text: string) => void;
} => {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>();
  const pressed = useRef<Element | null>(null);
  useEffect(() => {
    if (!busy && document.activeElement === document.body) {
      const button = pressed.current;
      if (button instanceof HTMLElement) {
        // The second takes it when the first is still disabled.
        button.closest("section")?.focus();
        button.focus();
      }
    }
  }, [busy]);
  const make: MakeChange = async ({ send, done, failed, onConflict }) => {
    pressed.current = document.activeElement;
    setBusy(true);
    setNotice(undefined);
    try {
      await send();
      setNotice({ ok: true, text: done, awaited: true });
      onDone();
      return true;
    } catch (error) {
      const kind = error instanceof AdminApiError ? error.kind : "server";
      if (kind === "conflict" && onConflict !== undefined) {
        onConflict();
      } else {
        setNotice({ ok: false, text: failed + REASONS[kind], awaited: false });
      }
      return false;
    } finally {
      setBusy(false);
    }
  };
  const conclude = (ok: boolean, text: string): void => {
    setNotice({ ok, text, awaited: false });
  };
  return { busy, notice, make, conclude };
};
