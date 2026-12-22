import { useState, type JSX } from "react";
import { useLoaded } from "../use-loaded";
import type { AdminApi } from "./admin-api";
import { DictionarySection } from "./dictionary-section";
import { RemovalDialog } from "./removal-dialog";
import { RunsSection } from "./runs-section";
import { Section } from "./section";
import { SectionNav } from "./section-nav";
import type { Settings } from "./settings";
import { AccountsForm, PartsOfSpeechForm } from "./settings-forms";
import { useChanges } from "./use-changes";
import { WordsSection } from "./words-section";

const SOON = "解析を依頼しました（20 分以内に反映されます）";
const SAVED = {
  done: `保存しました。${SOON}`,
  failed: "保存できませんでした。",
};
const REMOVED = { ...SAVED, failed: "削除できませんでした。" };
const REQUESTED = { done: SOON, failed: "解析を依頼できませんでした。" };

const SECTIONS = {
  runs: { id: "runs", title: "解析の状態" },
  accounts: { id: "accounts", title: "アカウント" },
  parts: { id: "parts-of-speech", title: "品詞" },
  words: { id: "excluded-words", title: "除外語" },
  dictionary: { id: "user-dictionary", title: "ユーザー辞書" },
};

interface Removal {
  readonly name: string;
  readonly send: () => Promise<void>;
  /** Reads the list again that held the item. */
  readonly refresh: () => void;
}

export const AdminPage = ({ api }: { readonly api: AdminApi }): JSX.Element => {
  const runs = useLoaded(api.fetchRuns);
  const settings = useLoaded(api.fetchSettings);
  const words = useLoaded(api.fetchWords);
  const entries = useLoaded(api.fetchEntries);
  const { busy, notice, make } = useChanges(runs.retry);
  const [savedHere, setSavedHere] = useState<Settings>();
  const [removal, setRemoval] = useState<Removal>();

  const save = async (next: Settings): Promise<void> => {
    if (await make({ ...SAVED, send: () => api.saveSettings(next) })) {
      setSavedHere(next);
    }
  };
  const remove = async ({ send, refresh }: Removal): Promise<void> => {
    await make({ ...REMOVED, send });
    // Also after a failure: the item may be gone already.
    refresh();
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
          <WordsSection
            id={SECTIONS.words.id}
            words={words}
            busy={busy}
            onAdd={async (word, onConflict) => {
              const send = () => api.addWord(word);
              const added = await make({ ...SAVED, send, onConflict });
              words.retry();
              return added;
            }}
            onRemove={(word) => {
              setRemoval({
                name: word,
                send: () => api.removeWord(word),
                refresh: words.retry,
              });
            }}
          />
          <DictionarySection
            id={SECTIONS.dictionary.id}
            entries={entries}
            busy={busy}
            onAdd={async (entry, onConflict) => {
              const send = () => api.addEntry(entry);
              const added = await make({ ...SAVED, send, onConflict });
              entries.retry();
              return added;
            }}
            onRemove={(surface) => {
              setRemoval({
                name: surface,
                send: () => api.removeEntry(surface),
                refresh: entries.retry,
              });
            }}
          />
        </main>
      </div>
      {removal === undefined ? null : (
        <RemovalDialog
          name={removal.name}
          onAnswer={(confirmed) => {
            setRemoval(undefined);
            if (confirmed) {
              void remove(removal);
            }
          }}
        />
      )}
    </div>
  );
};
