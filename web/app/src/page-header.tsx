import type { JSX } from "react";
import { formatJapanTime } from "./japan-time";

export const PageHeader = ({
  analyzedAt,
}: {
  readonly analyzedAt: string | null;
}): JSX.Element => (
  <header>
    <h1>ブログモ</h1>
    {analyzedAt === null ? null : <p>最終解析 {formatJapanTime(analyzedAt)}</p>}
  </header>
);
