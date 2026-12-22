const japan = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

type Part = (type: Intl.DateTimeFormatPartTypes) => string;

const partsInJapan = (time: string): Part => {
  // The parts, not the formatted text, whose punctuation follows the browser's data.
  const parts = new Map(
    japan.formatToParts(new Date(time)).map(({ type, value }) => [type, value]),
  );
  return (type) => String(parts.get(type));
};

/** A time of the API as `12/17 06:03` in Japan, wherever the reader is. */
export const formatJapanShortTime = (time: string): string => {
  const part = partsInJapan(time);
  return `${part("month")}/${part("day")} ${part("hour")}:${part("minute")}`;
};

/** The same with the year, as `2026/12/17 06:03`. */
export const formatJapanTime = (time: string): string =>
  `${partsInJapan(time)("year")}/${formatJapanShortTime(time)}`;
