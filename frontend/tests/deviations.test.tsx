import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { cases } from "../mock/plant.ts";
import type { Run } from "../src/api/types";
import { openApp } from "./app";

const listPath = "/api/runs/r2/deviations";
const deviations = cases.map(({ deviation }) => deviation);
const rowsOf = (table: HTMLElement) => within(table).getAllByRole("row").slice(1);

test("lists what to investigate first, and keeps watch items closed with their count", async () => {
  openApp("/columns/c1/deviations");
  const investigate = await screen.findByRole("region", { name: "5 to investigate" });
  expect(rowsOf(within(investigate).getByRole("table"))).toHaveLength(5);

  const summary = screen.getByText("2 watch items");
  const watch = summary.closest("details");
  expect(watch?.open).toBe(false);
  await userEvent.click(summary);
  expect(watch?.open).toBe(true);
  expect(watch && rowsOf(within(watch).getByRole("table"))).toHaveLength(2);
});

test("open items come first, and a watch item does not ask for a conclusion", async () => {
  openApp("/columns/c1/deviations");
  const investigate = await screen.findByRole("region", { name: "5 to investigate" });
  const conclusions = rowsOf(within(investigate).getByRole("table")).map((row) => row.lastElementChild?.textContent);
  expect(conclusions.map((text) => text?.includes("To review"))).toEqual([true, true, true, true, false]);
  expect(conclusions.at(-1)).toMatch(/Already known20 Dec 2026, from an earlier run/);

  const watch = screen.getByText("2 watch items").closest("details") as HTMLElement;
  expect(within(watch).queryByText("To review")).toBeNull();
  expect(within(watch).getAllByText("Not needed")).toHaveLength(2);
});

test("the list names every measurement that changed, not only the first", async () => {
  openApp("/columns/c1/deviations");
  const row = (await screen.findByRole("link", { name: "8 Oct 2026, 00:00" })).closest("tr");
  expect(row?.textContent).toContain("Reflux ratio is higher than in comparable periods.Also different: column pressure drop");
});

test("when no time could be compared, the result does not look like normal steam use", async () => {
  const lost = [{ id: "balance", label: "Material balance error", hours: 900, usable: false }];
  const { server } = openApp("/columns/c1/deviations", ({ path }) => {
    if (path === listPath) return Response.json([]);
    if (path !== "/api/columns/c1/runs") return undefined;
    const { json } = server.respond("GET", new URL(`http://mock${path}`), Buffer.alloc(0));
    const [run]: Run[] = JSON.parse(json ?? "[]");
    return Response.json([{ ...run, summary: { ...run?.summary, usable_share: 0, time_shares: lost } }]);
  });
  const region = await screen.findByRole("region", { name: "No result: the app could not compare any time" });
  expect(region.textContent).toContain("This does not mean that steam use is normal.");
  expect(region.textContent).toContain("Check the three flow meters");
  expect(screen.queryByText(/^Nothing reached the investigate level/)).toBeNull();
});

test("opening the screen asks for each answer once", async () => {
  const { calls } = openApp("/columns/c1/deviations");
  await screen.findByRole("region", { name: "Specific steam over time" });
  const paths = calls.map(({ method, path }) => `${method} ${path}`);
  expect(paths.toSorted()).toEqual([...new Set(paths)].toSorted());
});

test("an off-spec warning has its own label and gives steam per tonne of feed", async () => {
  openApp("/columns/c1/deviations");
  const label = await screen.findByText("High steam while product is off-spec", { selector: "td *" });
  const row = label.closest("tr");
  expect(row?.textContent).toMatch(/0\.\d\d t\/t feed/);
});

test("the summary counts watch items and off-spec warnings", async () => {
  openApp("/columns/c1/deviations");
  const valueOf = async (term: string) => (await screen.findByText(term, { selector: "dt" })).nextElementSibling?.textContent;
  expect(await valueOf("Watch items")).toBe("2");
  expect(await valueOf("Off-spec warnings")).toBe("1");
  expect(await valueOf("To review")).toBe("4");
});

test("with only watch items, says that nothing reached the investigate level", async () => {
  openApp("/columns/c1/deviations", ({ path }) =>
    path === listPath ? Response.json(deviations.filter(({ level }) => level === "watch")) : undefined,
  );
  expect(await screen.findByText(/^Nothing reached the investigate level in 74% of the operating time/)).toBeTruthy();
  expect(screen.getByText("2 watch items")).toBeTruthy();
});

test("without deviations, shows no watch section", async () => {
  openApp("/columns/c1/deviations", ({ path }) => (path === listPath ? Response.json([]) : undefined));
  await screen.findByText(/^Nothing reached the investigate level/);
  expect(screen.queryByText(/watch items?$/, { selector: "summary *" })).toBeNull();
});
