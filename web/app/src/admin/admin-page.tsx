import type { JSX } from "react";
import { useLoaded } from "../use-loaded";
import type { AdminApi } from "./admin-api";
import { RunsSection } from "./runs-section";
import { useChanges } from "./use-changes";

const SOON = "解析を依頼しました（20 分以内に反映されます）";
const REQUESTED = { done: SOON, failed: "解析を依頼できませんでした。" };

export const AdminPage = ({ api }: { readonly api: AdminApi }): JSX.Element => {
  const runs = useLoaded(api.fetchRuns);
  const { busy, notice, make } = useChanges(runs.retry);

  return (
    <div className="admin">
      <header>
        <h1>Tech Blog Word Cloud — 管理</h1>
        <p>Cloudflare Access でログイン中</p>
      </header>
      <div className="body">
        <main>
          <div className="notices">
            {/* Always here: a live region that comes with its text is not announced. */}
            <p role="status">{notice?.ok === true ? notice.text : ""}</p>
            {notice?.ok === false ? <p role="alert">{notice.text}</p> : null}
          </div>
          <RunsSection
            id="runs"
            runs={runs}
            busy={busy}
            onUpdate={() => {
              void make({ ...REQUESTED, send: api.requestAnalysis });
            }}
          />
        </main>
      </div>
    </div>
  );
};
