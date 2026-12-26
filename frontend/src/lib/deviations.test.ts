import { describe, expect, test } from "vitest";
import type { Deviation, Level, Period, RuleSet, Signal } from "../api/types";
import { byLevel, changedSignals, levelRule, periodMark, steamPer } from "./deviations";

const period: Period = {
  id: 1, start: "2026-08-05T00:00:00Z", end: "2026-08-05T08:00:00Z", status: "normal", reason: null, grade: "Standard", basis: "product",
  specific_steam: 1.2, expected: 1.18, expected_low: 1.14, expected_high: 1.22, comparable_count: 20, steam_flow: 4.8, feed_flow: 10,
  column_pressure: 1.1, feed_composition: 40, purity: 99.6, purity_sampled_at: "2026-08-05T06:00:00Z", off_spec_share: 0, deviation_id: null,
};

const deviation = (id: string, level: Level, excess_steam_t: number): Deviation => ({
  id, level, excess_steam_t, run_id: "r", kind: "high_steam", level_reason: "", basis: "product", off_spec_share: 0, purity: 99.6,
  purity_limit: 99.5, purity_sampled_at: null, checks: [], start: "", end: "", hours: 8, period_count: 1, grade: "Standard", specific_steam: 1.3,
  expected: 1.18, expected_low: 1.14, expected_high: 1.22, excess_pct: 10, excess_steam_low_t: 0, excess_steam_high_t: 0,
  estimated_value: null, currency: null, comparable_count: 20, signals: [], review: null,
});

test("byLevel separates the levels and puts the most excess steam first", () => {
  const groups = byLevel([deviation("a", "watch", 90), deviation("b", "investigate", 10), deviation("c", "investigate", 40)]);
  expect(groups.investigate.map(({ id }) => id)).toEqual(["c", "b"]);
  expect(groups.watch.map(({ id }) => id)).toEqual(["a"]);
});

test("byLevel puts items without a conclusion first", () => {
  const review: Deviation["review"] = {
    conclusion: "known", comment: "", minutes_spent: null, reviewed_by: "A", reviewed_at: "", carried_over: false,
  };
  const groups = byLevel([{ ...deviation("done", "investigate", 90), review }, deviation("open", "investigate", 10)]);
  expect(groups.investigate.map(({ id }) => id)).toEqual(["open", "done"]);
});

test("levelRule gives the limits of the rules that the run used", () => {
  const rules: RuleSet = {
    id: "r", version: 2, values: { watch_increase_pct: 2, investigate_increase_pct: 6 }, note: "", created_at: "", created_by: "",
    approved_at: null, approved_by: null,
  };
  expect(levelRule("investigate", rules)).toBe(
    "Steam use is at least 6% higher than expected. An increase from 2% to 6% is also here when another measurement changed clearly.",
  );
  expect(levelRule("watch", rules)).toContain("2% to 6% higher");
  expect(levelRule("watch", undefined)).toBe("A smaller increase.");
});

test("changedSignals leaves out the duty, because it only repeats the steam flow", () => {
  const signal = (meaning: string, direction: Signal["direction"]): Signal => ({
    meaning, direction, label: meaning, unit: "", actual: 2, comparable_median: 1, comparable_low: 1, comparable_high: 1, text: "",
  });
  const signals = [signal("reflux_ratio", "higher"), signal("column_dp", "similar"), signal("duty_gj_h", "higher")];
  expect(changedSignals({ signals }).map(({ meaning }) => meaning)).toEqual(["reflux_ratio"]);
});

describe("periodMark", () => {
  const levels = new Map<string, Level>([["d1", "investigate"], ["d2", "watch"]]);

  test("a period takes the level of its deviation", () => {
    expect(periodMark({ ...period, status: "high", deviation_id: "d1" }, levels)).toBe("investigate");
    expect(periodMark({ ...period, status: "high", deviation_id: "d2" }, levels)).toBe("watch");
  });

  test("one high period without a deviation is not an alert", () => {
    expect(periodMark({ ...period, status: "high" }, levels)).toBe("high");
    expect(periodMark(period, levels)).toBe("normal");
  });
});

describe("steamPer", () => {
  test("keeps the calculated value when the basis is the same", () => {
    expect(steamPer(period, "product")).toBe(1.2);
  });

  test("converts an on-spec period to steam per tonne of feed", () => {
    expect(steamPer(period, "feed")).toBeCloseTo(0.48);
  });

  test("gives no value when it cannot convert", () => {
    expect(steamPer({ ...period, feed_flow: 0 }, "feed")).toBeNull();
    expect(steamPer({ ...period, steam_flow: null }, "feed")).toBeNull();
    expect(steamPer({ ...period, basis: "feed" }, "product")).toBeNull();
  });
});
