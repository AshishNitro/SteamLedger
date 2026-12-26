import type { ExpectedBand, Signal, TrendSeries } from "../api/types";
import { contains } from "./interval";

type Point = TrendSeries["points"][number];

interface Reading {
  time: number;
  value: number;
}

// Quality stays directly below steam: less steam at lower purity is not an improvement.
const trendOrder = [
  "steam_flow", "distillate_purity", "feed_flow", "feed_composition", "column_pressure", "reflux_flow", "feed_temperature",
  "top_temperature", "bottom_temperature", "condensate_temperature", "column_dp",
];
const alwaysShown = ["steam_flow", "distillate_purity", "feed_flow"];

const place = ({ meaning }: TrendSeries) => {
  const position = trendOrder.indexOf(meaning);
  return position < 0 ? trendOrder.length : position;
};

/** All trends in the order that an engineer reads them. */
export const inOrder = (series: TrendSeries[]) => series.toSorted((a, b) => place(a) - place(b));

/** Steam, quality, and feed, then each measurement that is not as usual in this deviation. */
export function mainTrends(series: TrendSeries[], signals: Signal[]): TrendSeries[] {
  const changed = signals.filter(({ direction }) => direction !== "similar").map(({ meaning }) => meaning);
  const shown = new Set([...alwaysShown, ...changed]);
  // The reflux ratio is calculated. Its trend is the reflux flow.
  if (shown.has("reflux_ratio")) shown.add("reflux_flow");
  return inOrder(series).filter(({ meaning }) => shown.has(meaning));
}

function indexAtOrBefore(points: Point[], ms: number): number {
  let low = 0;
  let high = points.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    const point = points[middle];
    if (point && point[0] <= ms) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

/** Value under the cursor: nearest on a line, last sample on laboratory points, nothing inside a gap. */
export function readingAt(points: Point[], ms: number, style: TrendSeries["style"]): Reading | null {
  const index = indexAtOrBefore(points, ms);
  const before = points[index];
  if (style === "points" || before?.[0] === ms) {
    return before && before[1] !== null ? { time: before[0], value: before[1] } : null;
  }
  const after = points[index + 1];
  if (!before || !after || before[1] === null || after[1] === null) return null;
  const nearest = ms - before[0] <= after[0] - ms ? before : after;
  return nearest[1] === null ? null : { time: nearest[0], value: nearest[1] };
}

export function bandAt(bands: ExpectedBand[], ms: number): ExpectedBand | undefined {
  return bands.find((band) => contains(band, ms));
}

export function pointsAbove(points: Point[], bands: ExpectedBand[]): Point[] {
  const spans = bands.map((band) => ({ start: Date.parse(band.start), end: Date.parse(band.end), high: band.high }));
  return points.filter(([ms, value]) => {
    const span = spans.find((candidate) => candidate.start <= ms && ms < candidate.end);
    return value !== null && span !== undefined && value > span.high;
  });
}

export function unusedSpans(periods: { start: string; end: string }[], start: number, end: number): [number, number][] {
  const spans: [number, number][] = [];
  let cursor = start;
  for (const period of periods) {
    const from = Date.parse(period.start);
    if (from > cursor) spans.push([cursor, from]);
    cursor = Math.max(cursor, Date.parse(period.end));
  }
  if (end > cursor) spans.push([cursor, end]);
  return spans;
}
