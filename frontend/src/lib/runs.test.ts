import { describe, expect, test } from "vitest";
import { changesAfter, runTime } from "./runs";

const file = (id: string, deleted = false) => ({ id, name: id, sha256: "", deleted });
const run = { files: [file("a"), file("b")], mapping_version: 1, rules_version: 1, rules_approved: false,
  events_changed: false, settings_changed: false };
const setup = { files_imported: 2, mapping_version: 1 };
const rules = { version: 1, approved_at: null };

describe("changesAfter", () => {
  test("finds nothing when data, tags, and rules are the same", () => {
    expect(changesAfter(run, setup, rules)).toEqual([]);
    expect(changesAfter(run, setup, undefined)).toEqual([]);
  });

  test("sees a new file, also when it replaces a deleted one", () => {
    expect(changesAfter(run, { ...setup, files_imported: 3 }, rules)).toEqual(["A file was imported"]);
    const replaced = { ...run, files: [file("a", true), file("b")] };
    expect(changesAfter(replaced, setup, rules)).toEqual(["A file was deleted", "A file was imported"]);
    expect(changesAfter(replaced, { ...setup, files_imported: 1 }, rules)).toEqual(["A file was deleted"]);
  });

  test("sees new rules, and an approval that the result does not have yet", () => {
    expect(changesAfter(run, setup, { ...rules, version: 2 })).toEqual(["The rules changed"]);
    expect(changesAfter(run, setup, { ...rules, approved_at: "2026-12-22T08:00:00Z" })).toEqual(["The rules were approved"]);
    expect(changesAfter({ ...run, rules_approved: true }, setup, { ...rules, approved_at: "2026-12-20T08:00:00Z" })).toEqual([]);
  });

  test("sees changed events and column settings", () => {
    expect(changesAfter({ ...run, events_changed: true, settings_changed: true }, setup, rules)).toEqual([
      "The events changed", "The column settings changed",
    ]);
  });
});

test("runTime uses seconds for a short run and minutes for a long one", () => {
  const took = (finished_at: string | null) => runTime({ created_at: "2026-12-21T10:00:00Z", finished_at });
  expect([took("2026-12-21T10:00:09Z"), took("2026-12-21T10:04:10Z"), took(null)]).toEqual(["9 s", "4 min", null]);
});
