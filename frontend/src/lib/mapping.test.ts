import { describe, expect, test } from "vitest";
import type { Meaning, Tag } from "../api/types";
import { checkMapping, draftFromTags, onNewTags, unitLabel, unitsInFile, withSuggestions } from "./mapping";

const meaning = (id: string, required: boolean, source: Meaning["source"] = "historian"): Meaning => ({
  id, label: id, group: "flow", source, required, unit: "t/h", units: ["t/h", "kg/h"], help: "",
});
const meanings = [meaning("feed_flow", true), meaning("steam_flow", true), meaning("reflux_flow", false),
  meaning("distillate_purity", true, "lab")];
const tag = (id: number, over: Partial<Tag> = {}): Tag => ({
  id, name: `T${id}`, source: "historian", description: "", file_unit: "", known_units: [], count: 1, first: null, last: null,
  minimum: null, maximum: null, spark: [], meaning: null, unit: null, suggestion: null, ...over,
});

describe("checkMapping", () => {
  test("accepts a mapping with every required meaning and a unit", () => {
    const result = checkMapping(new Map([
      [1, { meaning: "feed_flow", unit: "kg/h" }],
      [2, { meaning: "steam_flow", unit: "t/h" }],
      [3, { meaning: "distillate_purity", unit: "t/h" }],
    ]), meanings);
    expect(result).toEqual({ problems: new Map(), missingRequired: [] });
  });

  test("reports both tags when two tags share one meaning", () => {
    const { problems } = checkMapping(new Map([
      [1, { meaning: "feed_flow", unit: "t/h" }],
      [2, { meaning: "feed_flow", unit: "t/h" }],
    ]), meanings);
    expect([...problems.keys()]).toEqual([1, 2]);
  });

  test("reports a meaning without a unit", () => {
    const { problems } = checkMapping(new Map([[1, { meaning: "feed_flow", unit: "" }]]), meanings);
    expect(problems.get(1)).toEqual({ field: "unit", text: "Choose a unit." });
  });

  test("lists required meanings that no tag has", () => {
    const { missingRequired } = checkMapping(new Map([[1, { meaning: "feed_flow", unit: "t/h" }]]), meanings);
    expect(missingRequired.map((m) => m.id)).toEqual(["steam_flow", "distillate_purity"]);
  });
});

test("the user's own changes stay when a newer mapping arrives", () => {
  const before = [tag(1, { meaning: "feed_flow", unit: "t/h" }), tag(2, { meaning: "steam_flow", unit: "t/h" }), tag(3)];
  const after = [tag(1, { meaning: "feed_flow", unit: "kg/h" }), tag(2, { meaning: "steam_flow", unit: "t/h" }), tag(3), tag(4)];
  const draft = new Map(draftFromTags(before));
  draft.delete(2);
  draft.set(3, { meaning: "reflux_flow", unit: "kg/h" });
  expect(onNewTags(draft, before, after)).toEqual(new Map([
    [1, { meaning: "feed_flow", unit: "kg/h" }],
    [3, { meaning: "reflux_flow", unit: "kg/h" }],
  ]));
});

describe("units", () => {
  const pressure = { ...meaning("column_pressure", true), unit: "bar", units: ["bar", "bar(g)", "mbar"] };

  test("a unit in the file counts only when the meaning can have it", () => {
    expect(unitsInFile(tag(1, { file_unit: "bara", known_units: ["bar"] }), pressure)).toEqual(["bar"]);
    expect(unitsInFile(tag(1, { file_unit: "bar", known_units: ["bar", "bar(g)"] }), pressure)).toEqual(["bar", "bar(g)"]);
    expect(unitsInFile(tag(1, { file_unit: "degC", known_units: ["degC"] }), pressure)).toEqual([]);
  });

  test("an absolute pressure ends with (a), and a pressure drop does not", () => {
    expect(pressure.units.map((unit) => unitLabel(unit, pressure))).toEqual(["bar(a)", "bar(g)", "mbar(a)"]);
    expect(unitLabel("mbar", { ...meaning("column_dp", false), units: ["mbar", "bar"] })).toBe("mbar");
  });
});

describe("withSuggestions", () => {
  test("fills empty rows and keeps what the engineer already chose", () => {
    const tags = [
      tag(1, { meaning: "reflux_flow", unit: "t/h", suggestion: { meaning: "feed_flow", unit: "t/h", reason: "" } }),
      tag(2, { suggestion: { meaning: "steam_flow", unit: "kg/h", reason: "" } }),
    ];
    const draft = withSuggestions(draftFromTags(tags), tags);
    expect(draft.get(1)).toEqual({ meaning: "reflux_flow", unit: "t/h" });
    expect(draft.get(2)).toEqual({ meaning: "steam_flow", unit: "kg/h" });
  });

  test("does not give one meaning to two tags", () => {
    const suggestion = { meaning: "feed_flow", unit: "t/h", reason: "" };
    const tags = [tag(1, { suggestion }), tag(2, { suggestion })];
    const draft = withSuggestions(draftFromTags(tags), tags);
    expect(draft.has(1)).toBe(true);
    expect(draft.has(2)).toBe(false);
  });

  test("leaves the unit empty when the file's unit is unknown", () => {
    const tags = [tag(1, { suggestion: { meaning: "feed_flow", unit: null, reason: "" } })];
    expect(withSuggestions(new Map(), tags).get(1)).toEqual({ meaning: "feed_flow", unit: "" });
  });
});
