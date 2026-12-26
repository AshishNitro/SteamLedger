import { describe, expect, test } from "vitest";
import { formatBytes, formatDuration, formatMeasure, formatMoney, formatNumber, formatRough, formatShare } from "./format";

describe("formatNumber", () => {
  test("keeps useful digits for small and large values", () => {
    expect(formatNumber(1.0834)).toBe("1.08");
    expect(formatNumber(41.27)).toBe("41.3");
    expect(formatNumber(1234.6)).toBe("1,235");
  });

  test("keeps the digits that separate purities near 100", () => {
    expect(formatNumber(99.52, 2)).toBe("99.52");
  });

  test("never shows a negative zero", () => {
    expect(formatNumber(-0.001)).toBe("0.00");
  });

  test("says that a value is missing instead of showing zero", () => {
    expect(formatNumber(null)).toBe("No data");
  });
});

test("formatRough shows the size of any value", () => {
  expect([0.00101, 4.5359, 101.3, 4540, 12_345].map(formatRough)).toEqual(["0.00101", "4.54", "101", "4,540", "12,300"]);
});

test("formatMeasure writes plant units for people", () => {
  expect(formatMeasure(64.2, "degC")).toBe("64.2 °C");
  expect(formatMeasure(1.081, "t/t")).toBe("1.08 t/t");
  expect(formatMeasure(null, "t/h")).toBe("No data");
});

test("formatShare rounds without claiming all time is usable", () => {
  expect(formatShare(0.846)).toBe("85%");
  expect(formatShare(0.999)).toBe("99%");
  expect(formatShare(1)).toBe("100%");
  expect(formatShare(0.004)).toBe("<1%");
  expect(formatShare(0)).toBe("0%");
  expect(formatShare(0.99962, 1)).toBe("99.9%");
  expect(formatShare(0.9962, 1)).toBe("99.6%");
});

test("formatDuration switches from hours to days", () => {
  expect(formatDuration(0.5)).toBe("30 min");
  expect(formatDuration(7.5)).toBe("7.5 h");
  expect(formatDuration(100)).toBe("4.2 days");
});

test("formatMoney uses the site's currency", () => {
  expect(formatMoney(1234.5, "EUR")).toBe("€1,235");
});

test("formatBytes", () => {
  expect(formatBytes(900)).toBe("900 B");
  expect(formatBytes(3_500_000)).toBe("3.5 MB");
});
