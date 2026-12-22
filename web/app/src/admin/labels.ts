import type { EntryPos, RunReason, RunStatus } from "./settings";

export const POS_LABELS: Readonly<Record<EntryPos, string>> = {
  proper: "固有名詞",
  common: "普通名詞",
};

export const REASON_LABELS: Readonly<Record<RunReason, string>> = {
  schedule: "定期",
  settings: "設定",
  manual: "手動",
};

export const STATUS_LABELS: Readonly<
  Record<RunStatus, { readonly mark: string; readonly text: string }>
> = {
  queued: { mark: "○", text: "待機中" },
  in_progress: { mark: "●", text: "実行中" },
  success: { mark: "✓", text: "成功" },
  failure: { mark: "✕", text: "失敗" },
};
