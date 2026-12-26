import { describe, expect, test } from "vitest";
import type { Setup } from "../api/types";
import { nextStep, openTasks, stepStates } from "./setup";

const empty: Setup = {
  files_imported: 0, files_pending: 0, files_failed: 0, tags_found: 0, tags_mapped: 0, mapping_version: null,
  missing_required: ["feed_flow", "steam_flow"], events: 0, can_analyze: false, can_check_quality: false,
};

describe("stepStates", () => {
  test("a new column starts at import", () => {
    expect(stepStates(empty, null, null).import).toEqual({ state: "todo", note: "No files yet" });
    expect(nextStep(empty)).toBe("import");
  });

  test("a failed file needs attention even when other files imported", () => {
    const setup = { ...empty, files_imported: 2, files_failed: 1 };
    expect(stepStates(setup, null, null).import).toEqual({ state: "attention", note: "1 file failed" });
  });

  test("tags are not done while required meanings are missing", () => {
    const setup = { ...empty, files_imported: 1, tags_found: 9, tags_mapped: 4, mapping_version: 1 };
    expect(stepStates(setup, null, null).tags).toEqual({ state: "todo", note: "2 required missing" });
    expect(nextStep(setup)).toBe("tags");
  });

  test("tags with an unusual value need attention, also after an analysis", () => {
    const setup = { ...empty, files_imported: 1, tags_mapped: 8, mapping_version: 2, missing_required: [], can_analyze: true };
    expect(stepStates(setup, null, null, 1).tags).toEqual({ state: "attention", note: "1 to check" });
    expect(stepStates(setup, 0, 0.7, 2).tags).toEqual({ state: "attention", note: "2 to check" });
  });

  test("a complete mapping leads to deviations", () => {
    const setup = { ...empty, files_imported: 1, tags_mapped: 8, mapping_version: 2, missing_required: [], can_analyze: true };
    expect(stepStates(setup, null, null).tags).toEqual({ state: "done", note: "8 mapped" });
    expect(nextStep(setup)).toBe("deviations");
  });

  test("open deviations need attention and reviewed ones are done", () => {
    const setup = { ...empty, missing_required: [], can_analyze: true };
    expect(stepStates(setup, 3, null).deviations).toEqual({ state: "attention", note: "3 to review" });
    expect(stepStates(setup, 0, null).deviations).toEqual({ state: "done", note: "All reviewed" });
  });

  test("data quality shows the usable time once an analysis has measured it", () => {
    const setup = { ...empty, missing_required: [], can_check_quality: true, can_analyze: true };
    expect(stepStates(setup, null, null).quality).toEqual({ state: "none", note: "Ready to check" });
    expect(stepStates(setup, 0, 0.74).quality).toEqual({ state: "done", note: "74% usable" });
    expect(stepStates(empty, null, null).quality).toEqual({ state: "none", note: "Needs tags" });
    const deleting = { ...empty, files_imported: 1, files_pending: 1, missing_required: [], can_analyze: false };
    expect(stepStates(deleting, null, null).deviations).toEqual({ state: "none", note: "Waits for a file" });
  });
});

describe("openTasks", () => {
  const texts = (setup: Setup, open: number | null = null) => openTasks(setup, open).map((task) => `${task.step}: ${task.text}`);

  test("a new column needs its first files", () => {
    expect(texts(empty)).toEqual(["import: Import historian data and laboratory results"]);
  });

  test("names every open point before the first analysis, in the order of the work", () => {
    const setup = { ...empty, files_imported: 1, files_failed: 1, files_pending: 2 };
    expect(texts(setup)).toEqual([
      "import: Correct or delete 1 failed file",
      "import: Wait for 2 files in progress",
      "tags: Choose tags for 2 required measurements",
      "events: Mark shutdowns and grade changes",
    ]);
  });

  test("a complete setup leaves only the analysis", () => {
    const setup = { ...empty, files_imported: 2, missing_required: [], can_analyze: true, events: 3 };
    expect(texts(setup)).toEqual(["deviations: Run the first analysis"]);
  });

  test("an unusual value comes before the analysis", () => {
    const setup = { ...empty, files_imported: 2, missing_required: [], can_analyze: true, events: 3 };
    expect(openTasks(setup, null, 1).map(({ text }) => text)).toEqual(["Check the values of 1 tag", "Run the first analysis"]);
  });

  test("after an analysis, only the review is left", () => {
    const setup = { ...empty, files_imported: 2, missing_required: [], can_analyze: true };
    expect(texts(setup, 1)).toEqual(["deviations: Review 1 deviation"]);
    expect(texts(setup, 4)).toEqual(["deviations: Review 4 deviations"]);
    expect(texts(setup, 0)).toEqual([]);
  });
});
