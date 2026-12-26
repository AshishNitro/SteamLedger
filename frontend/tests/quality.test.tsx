import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { openApp } from "./app";

test("says which data problem costs the most time, and where to look", async () => {
  openApp("/columns/c1/quality");
  const first = await screen.findByRole("region", { name: "What to correct first" });
  const problems = within(first).getAllByRole("listitem");
  expect(problems.map((item) => within(item).getByText(/./, { selector: "strong" }).textContent)).toEqual([
    "Material balance error", "Missing or bad data", "Too few comparable periods",
  ]);
  expect(problems[0]?.textContent).toContain("4 days without a result");
  expect(within(first).getByRole("link", { name: "See the material balance" })).toBeTruthy();
});

test("shows repeated gaps of one tag as one entry with all its times", async () => {
  openApp("/columns/c1/quality");
  const flagged = await screen.findByRole("region", { name: "Flagged data" });
  const entry = within(flagged).getByText("Gap: Column pressure (PI-2102.PV)").closest("details") as HTMLElement;
  expect(entry.textContent).toContain("21 times, 21 h");
  expect(within(entry).getAllByRole("listitem", { hidden: true })).toHaveLength(21);
});
