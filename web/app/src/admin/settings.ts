/** What the admin API gives and takes (docs/api-design.md). */

export interface Settings {
  readonly qiitaUserId: string;
  readonly zennUsername: string;
  readonly includedPos: readonly string[];
}

export type EntryPos = "proper" | "common";

export interface Entry {
  readonly surface: string;
  readonly reading: string;
  readonly normalizedForm: string;
  readonly pos: EntryPos;
}

export type RunReason = "schedule" | "settings" | "manual";
export type RunStatus = "queued" | "in_progress" | "success" | "failure";

export interface Run {
  readonly reason: RunReason;
  readonly requestedAt: string;
  readonly status: RunStatus;
  readonly url: string | null;
}

export const hasEnded = ({ status }: Run): boolean =>
  status === "success" || status === "failure";
