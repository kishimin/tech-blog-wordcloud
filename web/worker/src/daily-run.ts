const HOUR_MS = 3_600_000;
const JST_OFFSET_MS = 9 * HOUR_MS;
const DAILY_RUN_HOUR_JST = 6;

export interface DailyRunWindow {
  /** Whether the daily analysis may be requested now: not before 6:00 JST. */
  due: boolean;
  /** The 6:00 JST of the current Japan date (UTC, ISO 8601): requests since then count as today's. */
  since: string;
}

/** The Japan date changes at 0:00 JST, so the daily run's day is taken from the clock shifted by 9 hours. */
export function dailyRunWindow(now: Date): DailyRunWindow {
  const shifted = new Date(now.getTime() + JST_OFFSET_MS);
  const since = new Date(
    Date.UTC(
      shifted.getUTCFullYear(),
      shifted.getUTCMonth(),
      shifted.getUTCDate(),
      DAILY_RUN_HOUR_JST,
    ) - JST_OFFSET_MS,
  );
  return { due: now.getTime() >= since.getTime(), since: since.toISOString() };
}
