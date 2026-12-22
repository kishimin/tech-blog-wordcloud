import { useState, type JSX } from "react";
import { useLoaded } from "../use-loaded";
import type { AdminApi } from "./admin-api";
import { RunsSection } from "./runs-section";
import { Section } from "./section";
import { SectionNav } from "./section-nav";
import type { Settings } from "./settings";
import { AccountsForm, PartsOfSpeechForm } from "./settings-forms";
import { useChanges } from "./use-changes";

const SOON = "解析を依頼しました（20 分以内に反映されます）";
const SAVED = {
  done: `保存しました。${SOON}`,
  failed: "保存できませんでした。",
};
const REQUESTED = { done: SOON, failed: "解析を依頼できませんでした。" };

const SECTIONS = {
  runs: { id: "runs", title: "解析の状態" },
  accounts: { id: "accounts", title: "アカウント" },
  parts: { id: "parts-of-speech", title: "品詞" },
};

export const AdminPage = ({ api }: { readonly api: AdminApi }): JSX.Element => {
  const runs = useLoaded(api.fetchRuns);
  const settings = useLoaded(api.fetchSettings);
  const { busy, notice, make } = useChanges(runs.retry);
  const [savedHere, setSavedHere] = useState<Settings>();

  const save = async (next: Settings): Promise<void> => {
    if (await make({ ...SAVED, send: () => api.saveSettings(next) })) {
      setSavedHere(next);
    }
  };
  /** The API takes the settings as a whole, so what a form is not about goes as it is saved. */
  const formProps = (read: Settings) => {
    const saved = savedHere ?? read;
    return {
      saved,
      busy,
      onSave: (part: Partial<Settings>) => {
        void save({ ...saved, ...part });
      },
    };
  };

  return (
    <div className="admin">
      <header>
        <h1>Tech Blog Word Cloud — 管理</h1>
        <p>Cloudflare Access でログイン中</p>
      </header>
      <div className="body">
        <SectionNav sections={Object.values(SECTIONS)} />
        <main>
          <div className="notices">
            {/* Always here: a live region that comes with its text is not announced. */}
            <p role="status">{notice?.ok === true ? notice.text : ""}</p>
            {notice?.ok === false ? <p role="alert">{notice.text}</p> : null}
          </div>
          <RunsSection
            id={SECTIONS.runs.id}
            runs={runs}
            busy={busy}
            onUpdate={() => {
              void make({ ...REQUESTED, send: api.requestAnalysis });
            }}
          />
          <Section {...SECTIONS.accounts} source={settings}>
            {(read) => <AccountsForm {...formProps(read)} />}
          </Section>
          <Section {...SECTIONS.parts} source={settings}>
            {(read) => <PartsOfSpeechForm {...formProps(read)} />}
          </Section>
        </main>
      </div>
    </div>
  );
};
