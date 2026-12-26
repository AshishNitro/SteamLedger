import { describe, expect, test } from "vitest";
import { exampleCsv, guessKind, kindIds } from "./plantFiles";

describe("guessKind", () => {
  test.each(kindIds)("knows its own example for %s", (kind) => {
    expect(guessKind(exampleCsv(kind, ["Standard"]))).toBe(kind);
  });

  test.each([
    ["Sample Time;Test;Result (wt%)\n", "lab"],
    ["\ufeffEvent Type\tStart Time\tEnd Time\n", "events"],
    ["Export of 12 May\n\nTag Name,Descriptor,Eng Units\n", "tag_list"],
    ["Tag,Description,Timestamp,Value\n", "historian"],
    ["Date,Time,FI-101 [kg/h],TI-101\n", "historian"],
  ])("knows other usual names: %j", (start, kind) => {
    expect(guessKind(start)).toBe(kind);
  });

  test.each(["", "FI-101,TI-101\n1,2\n", "Time,Test,Value\n2026-05-01 06:00,Purity,99.6\n", "PK\u0003\u0004 xl/workbook.xml"])(
    "does not guess when the header is not clear: %j",
    (start) => {
      expect(guessKind(start)).toBeNull();
    },
  );
});

describe("exampleCsv", () => {
  test("uses the grades of the column, because the importer refuses other grades", () => {
    expect(exampleCsv("events", ["Standard", 'High, "HP"'])).toContain(',"High, ""HP""",');
    expect(exampleCsv("events", ["Only"])).toContain("grade_change,2026-05-03 08:00,2026-05-03 14:00,Only,");
  });
});
