const HOUR = 3_600_000;
const DAY = 24 * HOUR;

type TimeStyle = "minute" | "day" | "time" | "monthDay";

const styles: Record<TimeStyle, Intl.DateTimeFormatOptions> = {
  minute: { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" },
  day: { day: "numeric", month: "short", year: "numeric" },
  time: { hour: "2-digit", minute: "2-digit", hourCycle: "h23" },
  monthDay: { day: "numeric", month: "short" },
};

const formatters = new Map<string, Intl.DateTimeFormat>();

function formatter(zone: string, key: string, options: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  const id = `${zone}|${key}`;
  let found = formatters.get(id);
  if (!found) {
    found = new Intl.DateTimeFormat("en-GB", { ...options, timeZone: zone });
    formatters.set(id, found);
  }
  return found;
}

interface WallClock {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
}

function wallClock(ms: number, zone: string): WallClock {
  const parts = formatter(zone, "parts", {
    year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric", hourCycle: "h23",
  }).formatToParts(ms);
  const read = (type: Intl.DateTimeFormatPartTypes) => Number(parts.find((part) => part.type === type)?.value);
  return { year: read("year"), month: read("month"), day: read("day"), hour: read("hour"), minute: read("minute") };
}

function offsetMs(ms: number, zone: string): number {
  const wall = wallClock(ms, zone);
  const minute = Math.floor(ms / 60_000) * 60_000;
  return Date.UTC(wall.year, wall.month - 1, wall.day, wall.hour, wall.minute) - minute;
}

function wallToUtc(year: number, month: number, day: number, hour: number, zone: string): number {
  const asUtc = Date.UTC(year, month - 1, day, hour);
  const guess = asUtc - offsetMs(asUtc, zone);
  return asUtc - offsetMs(guess, zone);
}

function isRepeatedHour(ms: number, zone: string): boolean {
  const offset = offsetMs(ms, zone);
  return offsetMs(ms + HOUR, zone) === offset - HOUR || offsetMs(ms - HOUR, zone) === offset + HOUR;
}

function offsetName(ms: number, zone: string): string {
  const hours = offsetMs(ms, zone) / HOUR;
  return `UTC${hours < 0 ? "-" : "+"}${Math.abs(hours)}`;
}

export function formatPlantTime(time: number | string, zone: string, style: TimeStyle): string {
  const ms = typeof time === "string" ? Date.parse(time) : time;
  const text = formatter(zone, style, styles[style]).format(ms);
  return style === "minute" && isRepeatedHour(ms, zone) ? `${text} (${offsetName(ms, zone)})` : text;
}

export function formatPlantRange(start: string, end: string, zone: string): string {
  return `${formatPlantTime(start, zone, "minute")} to ${formatPlantTime(end, zone, "minute")}`;
}

/** Value for an <input type="datetime-local">, in plant wall-clock time. */
export function plantTimeInput(time: string, zone: string): string {
  const wall = wallClock(Date.parse(time), zone);
  const two = (value: number) => String(value).padStart(2, "0");
  return `${wall.year}-${two(wall.month)}-${two(wall.day)}T${two(wall.hour)}:${two(wall.minute)}`;
}

export function tickLabel(ms: number, zone: string): string {
  const wall = wallClock(ms, zone);
  return formatPlantTime(ms, zone, wall.hour === 0 && wall.minute === 0 ? "monthDay" : "time");
}

interface TickStep {
  unit: "hour" | "day" | "month";
  size: number;
  length: number;
}

const tickSteps: TickStep[] = [
  ...[1, 2, 3, 6, 12].map((size) => ({ unit: "hour" as const, size, length: size * HOUR })),
  ...[1, 2, 7, 14].map((size) => ({ unit: "day" as const, size, length: size * DAY })),
  ...[1, 2, 3, 6].map((size) => ({ unit: "month" as const, size, length: size * 30 * DAY })),
];
const yearly: TickStep = { unit: "month", size: 12, length: 360 * DAY };

/** The smallest round step that needs no more than the given number of ticks. The same step is always the same object. */
export function tickStep(span: number, maxTicks: number): TickStep {
  return tickSteps.find(({ length }) => span / length <= maxTicks) ?? yearly;
}

/** Axis positions at round plant times. Positions are true UTC, so a clock change does not move data. */
export function plantTicks(start: number, end: number, zone: string, { unit, size }: TickStep): number[] {
  const first = wallClock(start, zone);
  const ticks: number[] = [];
  const add = (ms: number) => {
    if (ms >= start && ms <= end && ms !== ticks.at(-1)) ticks.push(ms);
  };

  if (unit === "month") {
    const months = Math.ceil((end - start) / (28 * DAY)) + 1;
    for (let i = 0; i <= months; i++) {
      if ((first.month - 1 + i) % size === 0) add(wallToUtc(first.year, first.month + i, 1, 0, zone));
    }
    return ticks;
  }

  const days = Math.ceil((end - start) / DAY) + 1;
  for (let i = 0; i <= days; i++) {
    if (unit === "hour") {
      for (let hour = 0; hour < 24; hour += size) add(wallToUtc(first.year, first.month, first.day + i, hour, zone));
    } else {
      const dayNumber = Date.UTC(first.year, first.month - 1, first.day + i) / DAY;
      // Day 4 of the Unix epoch is a Monday, so weekly ticks fall on Mondays.
      if ((dayNumber - 4) % size === 0) add(wallToUtc(first.year, first.month, first.day + i, 0, zone));
    }
  }
  return ticks;
}
