import { describe, expect, test } from "vitest";
import { convert } from "./units";

// The expected values come from backend/app/engine/units.py.
describe("convert", () => {
  test.each([
    [10_000, "kg/h", "t/h", 10],
    [100, "kg/min", "t/h", 6],
    [1, "kg/s", "t/h", 3.6],
    [10_000, "lb/h", "t/h", 4.5359237],
    [10, "klb/h", "t/h", 4.5359237],
    [212, "degF", "degC", 100],
    [340, "K", "degC", 66.85],
    [1010, "mbar", "bar", 1.01],
    [0.12, "bar(g)", "bar", 1.13325],
    [100, "kPa", "bar", 1],
    [100, "kPa(g)", "bar", 2.01325],
    [0.1, "MPa", "bar", 1],
    [14.5037738, "psi", "bar", 1],
    [0, "psi(g)", "bar", 1.01325],
    [760, "mmHg", "bar", 1.01325014],
    [10, "inH2O", "mbar", 24.908891],
    [0.995, "kg/kg", "wt%", 99.5],
    [500, "ppm(w)", "wt%", 0.05],
  ])("%d %s in %s", (value, from, to, expected) => {
    expect(convert(value, from, to)).toBeCloseTo(expected, 5);
  });

  test("gives nothing for a unit that it does not know", () => {
    expect(convert(1, "furlong", "bar")).toBeNull();
    expect(convert(1, "", "bar")).toBeNull();
  });
});
