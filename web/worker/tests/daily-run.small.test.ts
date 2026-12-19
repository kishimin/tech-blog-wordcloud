import { describe, expect, it } from "vitest";
import { dailyRunWindow } from "../src/daily-run";

describe("dailyRunWindow", () => {
  it.each([
    {
      clock: "0:00 JST",
      now: "2026-03-10T15:00:00Z",
      since: "2026-03-10T21:00:00.000Z",
    },
    {
      clock: "5:59:59 JST",
      now: "2026-03-10T20:59:59Z",
      since: "2026-03-10T21:00:00.000Z",
    },
    {
      clock: "6:00 JST",
      now: "2026-03-10T21:00:00Z",
      since: "2026-03-10T21:00:00.000Z",
    },
    {
      clock: "23:59 JST",
      now: "2026-03-11T14:59:00Z",
      since: "2026-03-10T21:00:00.000Z",
    },
  ])("starts at 6:00 JST of the Japan date at $clock", ({ now, since }) => {
    expect(dailyRunWindow(new Date(now)).since).toBe(since);
  });

  it.each([
    { clock: "5:59:59 JST", now: "2026-03-10T20:59:59.999Z", due: false },
    { clock: "6:00 JST", now: "2026-03-10T21:00:00Z", due: true },
    { clock: "12:00 JST", now: "2026-03-11T03:00:00Z", due: true },
  ])("is due at $clock only from 6:00 JST: $due", ({ now, due }) => {
    expect(dailyRunWindow(new Date(now)).due).toBe(due);
  });

  it("crosses a year end by Japan time", () => {
    expect(dailyRunWindow(new Date("2026-12-31T15:00:00Z")).since).toBe(
      "2026-12-31T21:00:00.000Z",
    );
    expect(dailyRunWindow(new Date("2026-12-31T21:00:00Z")).since).toBe(
      "2026-12-31T21:00:00.000Z",
    );
  });
});
