/** Renders the viewing page with its boundaries replaced, so that nothing leaves the test. */
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, vi } from "vitest";
import type { RenderCloud } from "../../src/cloud-renderer";
import type { PublicApi } from "../../src/public-api";
import type { SavePng } from "../../src/save-png";
import type {
  ListedUnit,
  UnitDetail,
  UnitListing,
  UnitRef,
  Word,
} from "../../src/units";
import { ViewingPage } from "../../src/viewing-page";

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
});

export const ALL: ListedUnit = { type: "all", key: "all", label: "全記事" };
export const QIITA: ListedUnit = {
  type: "source",
  key: "qiita",
  label: "Qiita",
};
export const ZENN: ListedUnit = { type: "source", key: "zenn", label: "Zenn" };
export const Y2026: ListedUnit = {
  type: "year",
  key: "2026",
  label: "2026年",
};
export const Y2025: ListedUnit = {
  type: "year",
  key: "2025",
  label: "2025年",
};
export const STATE: ListedUnit = {
  type: "article",
  key: "zenn:state",
  label: "Reactの状態管理入門",
};
export const MAP: ListedUnit = {
  type: "article",
  key: "qiita:map",
  label: "ＲＥＡＣＴで描く架空の地図",
};
export const DATA: ListedUnit = {
  type: "article",
  key: "qiita:data",
  label: "データ移行の手順書",
};

export const LISTING: UnitListing = {
  analyzedAt: "2026-12-16T21:03:12Z",
  units: [ALL, QIITA, ZENN, Y2026, Y2025, STATE, MAP, DATA],
};

/** `count` words named after the unit, by descending frequency. */
export const wordsOf = (unit: UnitRef, count: number): Word[] =>
  Array.from(
    { length: count },
    (_, index): Word => [`${unit.key}-${String(index)}`, 2000 - index],
  );

export const detailOf = (unit: ListedUnit, words = 150): UnitDetail => ({
  ...unit,
  stats: { articleCount: 1234, totalTokens: 51234, distinctTokens: 6120 },
  words: wordsOf(unit, words),
});

export const fakeApi = (listing: UnitListing = LISTING) => ({
  fetchUnits: vi.fn<PublicApi["fetchUnits"]>(() => Promise.resolve(listing)),
  fetchUnit: vi.fn<PublicApi["fetchUnit"]>(({ type, key }) => {
    const unit = listing.units.find(
      (each) => each.type === type && each.key === key,
    );
    return unit === undefined
      ? Promise.reject(new Error("404"))
      : Promise.resolve(detailOf(unit));
  }),
});

interface Drawing {
  readonly canvas: HTMLCanvasElement;
  readonly words: readonly Word[];
  readonly onDrawn: () => void;
  readonly onFailed: () => void;
  readonly cancel: () => void;
}

export const fakeRenderer = () => {
  const drawings: Drawing[] = [];
  const renderCloud: RenderCloud = (canvas, words, onDrawn, onFailed) => {
    const cancel = vi.fn();
    drawings.push({ canvas, words, onDrawn, onFailed, cancel });
    return cancel;
  };
  const latest = (): Drawing => {
    const drawing = drawings.at(-1);
    if (drawing === undefined) {
      throw new Error("nothing has been drawn");
    }
    return drawing;
  };
  const finish = (): void => {
    act(() => {
      latest().onDrawn();
    });
  };
  /** Ends the latest drawing as one whose font could not be read. */
  const fail = (): void => {
    act(() => {
      latest().onFailed();
    });
  };
  return { renderCloud, drawings, latest, finish, fail };
};

/** Lets the responses that are already there reach the page. */
export const settle = () =>
  act(() => new Promise<void>((resolve) => setImmediate(resolve)));

export const renderPage = async ({
  api = fakeApi(),
  search = "",
}: {
  api?: ReturnType<typeof fakeApi>;
  search?: string;
} = {}) => {
  window.history.replaceState(null, "", `/${search}`);
  const renderer = fakeRenderer();
  const savePng = vi.fn<SavePng>();
  const reloadPage = vi.fn<() => void>();
  const view = render(
    <ViewingPage
      api={api}
      renderCloud={renderer.renderCloud}
      savePng={savePng}
      reloadPage={reloadPage}
    />,
  );
  await settle();
  return { ...view, api, renderer, savePng, reloadPage };
};

export const click = async (element: HTMLElement) => {
  fireEvent.click(element);
  await settle();
};

export const type = async (element: HTMLElement, value: string) => {
  fireEvent.change(element, { target: { value } });
  await settle();
};

export const button = (name: string) =>
  screen.getByRole<HTMLButtonElement>("button", { name });
