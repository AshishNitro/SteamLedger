import { describe, expect, test } from "vitest";
import type { Meaning, Tag } from "../api/types";
import { findDoubts } from "./doubts";

const meaning = (id: string, group: Meaning["group"], unit: string, units: string[]): Meaning => ({
  id, label: id, group, source: "historian", required: true, unit, units, help: "",
});
const meanings = [
  ...["feed_flow", "distillate_flow", "bottoms_flow", "steam_flow"].map((id) => meaning(id, "flow", "t/h", ["t/h", "kg/h", "lb/h"])),
  ...["top_temperature", "bottom_temperature"].map((id) => meaning(id, "column", "degC", ["degC", "degF", "K"])),
  ...["distillate_purity", "feed_composition"].map((id) => meaning(id, "quality", "wt%", ["wt%", "kg/kg"])),
  meaning("column_pressure", "column", "bar", ["bar", "bar(g)", "mbar"]),
  meaning("column_dp", "column", "mbar", ["mbar", "bar"]),
];

interface Row {
  meaning: string;
  unit: string;
  typical: number;
  fileUnit?: string;
  knownUnits?: string[];
  minimum?: number;
  maximum?: number;
}

const flows: Row[] = [
  { meaning: "feed_flow", unit: "kg/h", typical: 10_000 },
  { meaning: "distillate_flow", unit: "kg/h", typical: 4_000 },
  { meaning: "bottoms_flow", unit: "kg/h", typical: 6_100 },
  { meaning: "steam_flow", unit: "t/h", typical: 4.8 },
];

/** Doubts for one tag per row. The tag ids are the positions of the rows. */
function doubtsFor(rows: Row[]): [number, string][] {
  const tags = rows.map(({ typical, fileUnit = "", knownUnits = [], minimum = typical, maximum = typical }, id): Tag => ({
    id, name: `T${id}`, source: "historian", description: "", file_unit: fileUnit, known_units: knownUnits, count: 1, first: null, last: null,
    minimum, maximum, spark: [typical, null, typical, typical * 1.01], meaning: null, unit: null, suggestion: null,
  }));
  const draft = new Map(rows.map((row, id) => [id, { meaning: row.meaning, unit: row.unit }]));
  const grades = [{ name: "Standard", min_purity: 99.5 }, { name: "High purity", min_purity: 99.85 }];
  const doubts = findDoubts(draft, tags, meanings, grades);
  return [...doubts].flatMap(([id, texts]) => texts.map((text): [number, string] => [id, text]));
}

describe("findDoubts", () => {
  test("a normal column gives none", () => {
    expect(doubtsFor([
      ...flows,
      { meaning: "column_pressure", unit: "mbar", typical: 1010 },
      { meaning: "column_dp", unit: "mbar", typical: 85 },
      { meaning: "top_temperature", unit: "degC", typical: 67.4 },
      { meaning: "bottom_temperature", unit: "degF", typical: 217 },
      { meaning: "distillate_purity", unit: "wt%", typical: 99.6 },
    ])).toEqual([]);
  });

  test("a shutdown with zero flow gives none", () => {
    expect(doubtsFor(flows.map((row) => ({ ...row, minimum: 0 })))).toEqual([]);
  });

  test("a unit that differs from the unit in the file", () => {
    expect(doubtsFor([{ meaning: "top_temperature", unit: "K", typical: 340, fileUnit: "degC", knownUnits: ["degC"] }])).toEqual([
      [0, "The file says °C, but you chose K."],
    ]);
  });

  test("gauge pressure where the file says absolute", () => {
    const pressure = { meaning: "column_pressure", unit: "bar(g)", typical: 1.1 };
    expect(doubtsFor([{ ...pressure, fileUnit: "bara", knownUnits: ["bar"] }])).toEqual([
      [0, "The file says bar(a), but you chose bar(g)."],
    ]);
    expect(doubtsFor([{ ...pressure, fileUnit: "bar", knownUnits: ["bar", "bar(g)"] }])).toEqual([]);
    expect(doubtsFor([{ ...pressure, fileUnit: "at", knownUnits: [] }])).toEqual([]);
  });

  test("1.01 mbar in place of 1.01 bar", () => {
    expect(doubtsFor([{ meaning: "column_pressure", unit: "mbar", typical: 1.01 }])).toEqual([
      [0, "0.00101 bar absolute is unusual here. Check the unit."],
    ]);
  });

  test("temperatures in °C that are read as K", () => {
    expect(doubtsFor([{ meaning: "top_temperature", unit: "K", typical: 67.4 }])).toEqual([
      [0, "-206 °C is unusual here. Check the unit."],
    ]);
  });

  test("a flow in the wrong unit breaks the material balance", () => {
    const [feed, ...others] = flows as [Row, ...Row[]];
    expect(doubtsFor([{ ...feed, unit: "lb/h" }, ...others])).toEqual([
      [0, "Feed is about 4.54 t/h, but distillate plus bottoms is about 10.1 t/h. Check the tag and the unit of these three flows."],
    ]);
  });

  test("a wrong feed flow does not blame the steam flow", () => {
    const [feed, ...others] = flows as [Row, ...Row[]];
    expect(doubtsFor([{ ...feed, unit: "t/h" }, ...others]).map(([id]) => id)).toEqual([0]);
  });

  test("a steam flow that is 1000 times too small", () => {
    const steam: Row = { meaning: "steam_flow", unit: "kg/h", typical: 4.8 };
    expect(doubtsFor([...flows.slice(0, 3), steam])).toEqual([
      [3, "Steam is about 0.0048 t/h for 10 t/h of feed. Check the tag and the unit."],
    ]);
  });

  test("top and bottom temperature that are exchanged", () => {
    expect(doubtsFor([
      { meaning: "top_temperature", unit: "degC", typical: 102.8 },
      { meaning: "bottom_temperature", unit: "degC", typical: 67.4 },
    ])).toEqual([[1, "The bottom (67.4 °C) is colder than the top (103 °C). Check if the two tags are exchanged."]]);
  });

  test("a purity that never reaches the lowest purity of a grade", () => {
    expect(doubtsFor([{ meaning: "distillate_purity", unit: "wt%", typical: 0.996, maximum: 0.9981 }])).toEqual([
      [0, "The highest result is 1.00 wt%. No grade allows less than 99.50 wt%, so all product would count as off-spec."],
    ]);
  });

  test("a composition above 100%", () => {
    expect(doubtsFor([{ meaning: "feed_composition", unit: "kg/kg", typical: 40 }])).toEqual([
      [0, "The highest result is 4,000 wt%. More than 100 wt% is not possible. Check the unit."],
    ]);
  });
});
