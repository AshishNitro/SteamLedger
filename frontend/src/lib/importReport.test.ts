import { expect, test } from "vitest";
import type { ImportReport } from "../api/types";
import { judgeImport } from "./importReport";

const report = (over: Partial<ImportReport>): ImportReport => ({
  rows_read: 1000, values_imported: 12_000, values_already_present: 0, conflicting_values: 0, duplicate_rows: 0, not_numeric: 0,
  rejected_times: 0, interval_seconds: 300, start: null, end: null, tags: [], notes: [], ...over,
});

test("a complete file", () => {
  expect(judgeImport(report({}))).toEqual({ state: "done", text: "The app used the complete file." });
});

test("values that another file has already are no loss", () => {
  expect(judgeImport(report({ values_already_present: 12_000, values_imported: 0, duplicate_rows: 12 }))).toEqual({
    state: "done", text: "The app used the complete file.",
  });
});

test("the importer can name a loss in its notes only", () => {
  expect(judgeImport(report({ notes: ["Tags without numbers, not imported: XV-1."] })).text).toBe(
    "The app used the file. Read the notes.",
  );
});

test("a few gaps are normal", () => {
  expect(judgeImport(report({ not_numeric: 38 }))).toEqual({
    state: "done", text: "<1% of the values are text, for example Bad. They became gaps. This is normal.",
  });
});

test("many texts need a check", () => {
  expect(judgeImport(report({ not_numeric: 3000 }))).toEqual({
    state: "attention", text: "20% of the values are text. They became gaps. Check the export.",
  });
});

test("rows without a usable time and different values need a check", () => {
  expect(judgeImport(report({ rejected_times: 100, conflicting_values: 3 }))).toEqual({
    state: "attention",
    text:
      "10% of the rows have no usable time, so the app did not use them. " +
      "3 values differ from an earlier value for the same time. The app kept the earlier ones.",
  });
});

test("a single row without a usable time is named, but it is not an alarm", () => {
  expect(judgeImport(report({ rejected_times: 1 }))).toEqual({
    state: "done", text: "<1% of the rows have no usable time, so the app did not use them.",
  });
});
