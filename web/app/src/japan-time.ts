const japan = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** A time of the API as `2026/12/17 06:03` in Japan, wherever the reader is. */
export const formatJapanTime = (time: string): string => {
  // The parts, not the formatted text, whose punctuation follows the browser's data.
  const parts = new Map(
    japan.formatToParts(new Date(time)).map(({ type, value }) => [type, value]),
  );
  const part = (type: Intl.DateTimeFormatPartTypes): string =>
    String(parts.get(type));
  return `${part("year")}/${part("month")}/${part("day")} ${part("hour")}:${part("minute")}`;
};
