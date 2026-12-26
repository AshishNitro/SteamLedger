import { describe, expect, test } from "vitest";
import type { QualityIssue, TagHealth } from "../api/types";
import { flaggedTimes, timeToWinBack } from "./quality";

const share = (id: string, hours: number, usable = false) => ({ id, label: id, hours, usable });

describe("timeToWinBack", () => {
  test("puts the data problem with the most lost hours first, and a short history last", () => {
    const shares = [share("normal", 3000, true), share("few_comparables", 488), share("bad_data", 18), share("balance", 96)];
    expect(timeToWinBack(shares).map(({ id }) => id)).toEqual(["balance", "bad_data", "few_comparables"]);
  });

  test("leaves out normal operation and reasons without lost time", () => {
    expect(timeToWinBack([share("shutdown", 106), share("unstable", 520), share("balance", 0)])).toEqual([]);
  });
});

describe("flaggedTimes", () => {
  const health = (tag: string, label: string): TagHealth => ({
    tag, label, meaning: tag, unit: "t/h", good_share: 1, gap_hours: 0, stuck_hours: 0, impossible_count: 0,
  });
  const tags = [health("FI-1", "Feed flow"), health("PI-1", "Column pressure")];
  const gap = (tag: string | null, start: string): QualityIssue => ({
    kind: "gap", tag, meaning: null, start, end: `${start} end`, count: 12, message: "No readings for 1 h.",
  });

  test("names the measurement and its tag", () => {
    expect(flaggedTimes([gap("PI-1", "a")], tags)).toEqual([
      { label: "Gap: Column pressure (PI-1)", start: "a", end: "a end", note: "No readings for 1 h." },
    ]);
  });

  test("shows a failure of several tags at the same time once", () => {
    expect(flaggedTimes([gap("PI-1", "a"), gap("FI-1", "a"), gap("PI-1", "b")], tags).map(({ label }) => label)).toEqual([
      "Gap: 2 tags", "Gap: Column pressure (PI-1)",
    ]);
  });

  test("a material balance error has no tag", () => {
    expect(flaggedTimes([{ ...gap(null, "a"), kind: "balance" }], tags)[0]?.label).toBe("Material balance error");
  });
});
