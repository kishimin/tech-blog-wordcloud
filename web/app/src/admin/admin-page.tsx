import { useEffect, useRef, useState, type JSX } from "react";
import type { AdminApi } from "./admin-api";
import { DictionarySection } from "./dictionary-section";
import { RemovalDialog } from "./removal-dialog";
import { RunsSection } from "./runs-section";
import { Section } from "./section";
import { SectionNav } from "./section-nav";
import { hasEnded, type Run, type Settings } from "./settings";
import { AccountsForm, PartsOfSpeechForm } from "./settings-forms";
import { useChanges } from "./use-changes";
import { useSource } from "./use-source";
import { WordsSection } from "./words-section";

const SOON = "解析を依頼しました（通常は数分で反映されます）";
const SAVED = {
  done: `保存しました。${SOON}`,
  failed: "保存できませんでした。",
};
const REMOVED = { ...SAVED, failed: "削除できませんでした。" };
const REQUESTED = { done: SOON, failed: "解析を依頼できませんでした。" };
const PUBLISHED = "反映されました";
const ANALYSIS_FAILED = "解析に失敗しました";

/** The answer to a request is worth more frequent reads than the list is by itself. */
const AWAITED_REFRESH_MS = 5_000;

const SECTIONS = {
  runs: { id: "runs", title: "解析の状態" },
  accounts: { id: "accounts", title: "アカウント" },
  parts: { id: "parts-of-speech", title: "品詞" },
  words: { id: "excluded-words", title: "除外語" },
  dictionary: { id: "user-dictionary", title: "ユーザー辞書" },
};

interface Removal {
  readonly name: string;
  readonly sectionId: string;
  readonly send: () => Promise<void>;
  /** Reads the list again that held the item. */
  readonly refresh: () => void;
}

export const AdminPage = ({ api }: { readonly api: AdminApi }): JSX.Element => {
  const runs = useSource(api.fetchRuns);
  const settings = useSource(api.fetchSettings);
  const words = useSource(api.fetchWords);
  const entries = useSource(api.fetchEntries);
  const [outdatedRuns, setOutdatedRuns] = useState<readonly Run[]>();
  // The list can be refreshed while a change is being sent.
  const latestRuns = useRef(runs.value);
  useEffect(() => {
    latestRuns.current = runs.value;
  }, [runs.value]);
  const { busy, notice, make, conclude } = useChanges(() => {
    setOutdatedRuns(latestRuns.current);
    runs.retry();
  });
  const awaited = notice?.awaited === true;
  // One run takes all that wait, so once none is left, the newest tells how this one went.
  const [newest] =
    runs.value !== outdatedRuns && runs.value?.every(hasEnded) === true
      ? runs.value
      : [];
  if (awaited && newest !== undefined) {
    const published = newest.status === "success";
    conclude(published, published ? PUBLISHED : ANALYSIS_FAILED);
  }
  const { loading: readingRuns, retry: readRuns } = runs;
  useEffect(() => {
    // Not an interval: a new read would give up a slow one before it is answered.
    if (!awaited || readingRuns) {
      return;
    }
    const timer = setTimeout(readRuns, AWAITED_REFRESH_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [awaited, readingRuns, readRuns]);
  /** What was saved since `read` was read. */
  const [savedHere, setSavedHere] = useState<{
    readonly read: Settings;
    readonly settings: Settings;
  }>();
  const [removal, setRemoval] = useState<Removal>();

  const save = async (read: Settings, next: Settings): Promise<void> => {
    if (await make({ ...SAVED, send: () => api.saveSettings(next) })) {
      setSavedHere({ read, settings: next });
    } else {
      // Only the answer may be lost. The next save must not turn back what was saved then.
      settings.retry();
    }
  };
  const remove = async ({ send, refresh }: Removal): Promise<void> => {
    await make({ ...REMOVED, send });
    // Also after a failure: the item may be gone already.
    refresh();
  };
  /** The API takes the settings as a whole, so what a form is not about goes as it is saved. */
  const formProps = (read: Settings) => {
    const saved = savedHere?.read === read ? savedHere.settings : read;
    return {
      saved,
      // Until they are read again, `saved` may be older than what a lost answer left saved.
      busy: busy || settings.loading || settings.failed,
      onSave: (part: Partial<Settings>) => {
        void save(read, { ...saved, ...part });
      },
    };
  };

  return (
    <div className="admin">
      <header>
        <h1>ブログモ — 管理</h1>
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
            outdated={outdatedRuns}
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
                sectionId: SECTIONS.words.id,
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
                sectionId: SECTIONS.dictionary.id,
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
              // The button behind the dialog goes away with its item.
              document.getElementById(removal.sectionId)?.focus();
              void remove(removal);
            }
          }}
        />
      )}
    </div>
  );
};
