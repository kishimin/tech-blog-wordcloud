/** Renders the admin site with its API replaced, so that nothing leaves the test. */
import { fireEvent, render, screen, within } from "@testing-library/react";
import { vi } from "vitest";
import type { AdminApi } from "../../src/admin/admin-api";
import { AdminPage } from "../../src/admin/admin-page";
import type { Entry, Run, Settings } from "../../src/admin/settings";
import { settle } from "./page";

export const SAVED: Settings = {
  qiitaUserId: "kakuu-user",
  zennUsername: "kakuu_writer",
  includedPos: ["名詞", "動詞"],
};

export const ENGINE: Entry = {
  surface: "架空エンジン",
  reading: "カクウエンジン",
  normalizedForm: "架空の機関",
  pos: "proper",
};

export const DONE: Run = {
  reason: "schedule",
  requestedAt: "2026-03-09T21:00:00.000Z",
  status: "success",
  url: "https://github.com/kishimin/tech-blog-wordcloud/actions/runs/1",
};

export const WAITING: Run = {
  reason: "manual",
  requestedAt: "2026-03-10T03:09:00.000Z",
  status: "queued",
  url: null,
};

export const fakeAdminApi = () => ({
  fetchSettings: vi.fn<AdminApi["fetchSettings"]>(() => Promise.resolve(SAVED)),
  fetchWords: vi.fn<AdminApi["fetchWords"]>(() =>
    Promise.resolve(["こと", "もの"]),
  ),
  fetchEntries: vi.fn<AdminApi["fetchEntries"]>(() =>
    Promise.resolve([ENGINE]),
  ),
  fetchRuns: vi.fn<AdminApi["fetchRuns"]>(() => Promise.resolve([DONE])),
  saveSettings: vi.fn<AdminApi["saveSettings"]>(() => Promise.resolve()),
  addWord: vi.fn<AdminApi["addWord"]>(() => Promise.resolve()),
  removeWord: vi.fn<AdminApi["removeWord"]>(() => Promise.resolve()),
  addEntry: vi.fn<AdminApi["addEntry"]>(() => Promise.resolve()),
  removeEntry: vi.fn<AdminApi["removeEntry"]>(() => Promise.resolve()),
  requestAnalysis: vi.fn<AdminApi["requestAnalysis"]>(() => Promise.resolve()),
});

export const renderAdmin = async (api = fakeAdminApi()) => {
  render(<AdminPage api={api} />);
  await settle();
  return api;
};

/** Leaves the focus nowhere, as a browser does when it disables the button that has it. */
export const loseFocus = (): void => {
  const other = document.createElement("button");
  document.body.append(other);
  other.focus();
  other.remove();
};

/** Sends the form of an input as the Enter key does, and gives whether the page would load again. */
export const submit = async (input: HTMLElement): Promise<boolean> => {
  const loadsAgain = fireEvent.submit(input);
  await settle();
  return loadsAgain;
};

/** A change that is sent, and answered only when the test says so. */
export const held = () => {
  let resolve: () => void = () => undefined;
  let reject: (error: Error) => void = () => undefined;
  const promise = new Promise<void>((accept, refuse) => {
    resolve = accept;
    reject = refuse;
  });
  return {
    send: () => promise,
    accept: async () => {
      resolve();
      await settle();
    },
    refuse: async (error: Error) => {
      reject(error);
      await settle();
    },
  };
};

export const section = (name: string) =>
  within(screen.getByRole("region", { name }));

export const status = () => screen.getByRole("status").textContent;

export const alerts = () =>
  screen.queryAllByRole("alert").map(({ textContent }) => textContent);

/** The text that `aria-describedby` ties to an element, or null. */
export const reasonOf = (element: HTMLElement): string | null => {
  const id = element.getAttribute("aria-describedby");
  return id === null
    ? null
    : (document.getElementById(id)?.textContent ?? "missing");
};
