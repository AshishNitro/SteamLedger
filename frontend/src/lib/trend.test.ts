import { describe, expect, test } from "vitest";
import type { Signal, TrendSeries } from "../api/types";
import { inOrder, mainTrends, pointsAbove, readingAt, unusedSpans } from "./trend";

const t0 = Date.parse("2026-08-01T00:00Z");
const minute = 60_000;
const iso = (minutes: number) => new Date(t0 + minutes * minute).toISOString();

describe("readingAt", () => {
  const points: [number, number | null][] = [[t0, 5], [t0 + 5 * minute, 6], [t0 + 10 * minute, null], [t0 + 60 * minute, 7]];

  test("reads the nearest value on a line", () => {
    expect(readingAt(points, t0 + 4 * minute, "line")).toEqual({ time: t0 + 5 * minute, value: 6 });
  });

  test("gives nothing inside a gap", () => {
    expect(readingAt(points, t0 + 30 * minute, "line")).toBeNull();
  });

  test("gives the last laboratory sample taken before the cursor", () => {
    const samples: [number, number | null][] = [[t0, 99.5], [t0 + 360 * minute, 99.7]];
    expect(readingAt(samples, t0 + 350 * minute, "points")).toEqual({ time: t0, value: 99.5 });
    expect(readingAt(samples, t0 - minute, "points")).toBeNull();
  });
});

describe("pointsAbove", () => {
  const bands = [{ start: iso(0), end: iso(10), low: 4, middle: 5, high: 6 }];

  test("keeps only values above the range of the period they belong to", () => {
    const points: [number, number | null][] = [[t0, 5], [t0 + 5 * minute, 7], [t0 + 9 * minute, null], [t0 + 20 * minute, 9]];
    expect(pointsAbove(points, bands)).toEqual([[t0 + 5 * minute, 7]]);
  });
});

describe("unusedSpans", () => {
  test("returns the time that no period covers", () => {
    const periods = [{ start: iso(10), end: iso(20) }, { start: iso(20), end: iso(30) }, { start: iso(50), end: iso(60) }];
    expect(unusedSpans(periods, t0, t0 + 70 * minute)).toEqual([
      [t0, t0 + 10 * minute], [t0 + 30 * minute, t0 + 50 * minute], [t0 + 60 * minute, t0 + 70 * minute],
    ]);
  });
});

describe("mainTrends", () => {
  const trends = ["steam_pressure", "reflux_flow", "feed_temperature", "distillate_purity", "feed_flow", "steam_flow"].map(
    (meaning): TrendSeries => ({ meaning, label: meaning, unit: "", tag: meaning, style: "line", points: [] }),
  );
  const signal = (meaning: string, direction: Signal["direction"]): Signal => ({
    meaning, direction, label: meaning, unit: "", actual: 1, comparable_median: 1, comparable_low: 1, comparable_high: 1, text: "",
  });
  const names = (series: TrendSeries[]) => series.map(({ meaning }) => meaning);

  test("shows steam, quality, and feed, and adds only what differs", () => {
    expect(names(mainTrends(trends, [signal("feed_temperature", "lower"), signal("column_dp", "similar")]))).toEqual([
      "steam_flow", "distillate_purity", "feed_flow", "feed_temperature",
    ]);
  });

  test("shows the reflux flow when the reflux ratio differs", () => {
    expect(names(mainTrends(trends, [signal("reflux_ratio", "higher")]))).toContain("reflux_flow");
  });

  test("inOrder keeps every trend, and puts unknown ones last", () => {
    expect(names(inOrder(trends))).toEqual([
      "steam_flow", "distillate_purity", "feed_flow", "reflux_flow", "feed_temperature", "steam_pressure",
    ]);
  });
});
