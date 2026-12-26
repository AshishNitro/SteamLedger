import { describe, expect, test } from "vitest";
import { formatPlantTime, plantTicks, plantTimeInput, tickLabel, tickStep } from "./plantTime";

const berlin = "Europe/Berlin";
const utc = (text: string) => Date.parse(text);

describe("formatPlantTime", () => {
  test("shows summer time before the clock change and winter time after it", () => {
    expect(formatPlantTime(utc("2026-10-24T10:00Z"), berlin, "minute")).toBe("24 Oct 2026, 12:00");
    expect(formatPlantTime(utc("2026-10-26T10:00Z"), berlin, "minute")).toBe("26 Oct 2026, 11:00");
  });

  test("names the zone offset for both readings of the repeated hour", () => {
    expect(formatPlantTime(utc("2026-10-25T00:30Z"), berlin, "minute")).toBe("25 Oct 2026, 02:30 (UTC+2)");
    expect(formatPlantTime(utc("2026-10-25T01:30Z"), berlin, "minute")).toBe("25 Oct 2026, 02:30 (UTC+1)");
  });

  test("uses the plant date, not the UTC date", () => {
    expect(formatPlantTime(utc("2026-08-31T22:30Z"), berlin, "day")).toBe("1 Sept 2026");
  });
});

describe("plantTicks", () => {
  const ticksFor = (start: number, end: number, maxTicks: number) => plantTicks(start, end, berlin, tickStep(end - start, maxTicks));

  test("places daily ticks at plant midnight on both sides of the clock change", () => {
    const ticks = ticksFor(utc("2026-10-23T20:00Z"), utc("2026-10-27T12:00Z"), 5);
    expect(ticks.map((t) => new Date(t).toISOString())).toEqual([
      "2026-10-23T22:00:00.000Z",
      "2026-10-24T22:00:00.000Z",
      "2026-10-25T23:00:00.000Z",
      "2026-10-26T23:00:00.000Z",
    ]);
  });

  test("uses the first day of the month for a six-month range", () => {
    const ticks = ticksFor(utc("2026-05-01T00:00Z"), utc("2026-10-31T00:00Z"), 8);
    expect(ticks.map((t) => formatPlantTime(t, berlin, "minute"))).toEqual([
      "1 Jun 2026, 00:00",
      "1 Jul 2026, 00:00",
      "1 Aug 2026, 00:00",
      "1 Sept 2026, 00:00",
      "1 Oct 2026, 00:00",
    ]);
  });

  test("uses whole plant hours for a short range", () => {
    const ticks = ticksFor(utc("2026-10-24T22:00Z"), utc("2026-10-25T10:00Z"), 5);
    expect(ticks.map((t) => formatPlantTime(t, berlin, "time"))).toEqual(["00:00", "03:00", "06:00", "09:00"]);
  });

  test("does not repeat a tick for the hour that the spring clock change skips", () => {
    const ticks = ticksFor(utc("2027-03-27T23:00Z"), utc("2027-03-28T03:00Z"), 5);
    expect(ticks.map((t) => formatPlantTime(t, berlin, "time"))).toEqual(["00:00", "01:00", "03:00", "04:00", "05:00"]);
  });
});

test("tickLabel shows the date at plant midnight and the time elsewhere", () => {
  expect(tickLabel(utc("2026-10-25T23:00Z"), berlin)).toBe("26 Oct");
  expect(tickLabel(utc("2026-10-26T05:00Z"), berlin)).toBe("06:00");
});

test("tickStep keeps its step while a zoom changes the span a little", () => {
  const day = 86_400_000;
  expect(tickStep(10 * day, 8)).toBe(tickStep(11 * day, 8));
  expect(tickStep(10 * day, 8)).not.toBe(tickStep(40 * day, 8));
  expect(tickStep(4000 * day, 8)).toMatchObject({ unit: "month", size: 12 });
});

describe("plantTimeInput", () => {
  test("gives the plant wall-clock time that a date and time field expects", () => {
    expect(plantTimeInput("2026-08-01T08:05:00Z", berlin)).toBe("2026-08-01T10:05");
    expect(plantTimeInput("2026-12-31T23:30:00Z", berlin)).toBe("2027-01-01T00:30");
  });
});
