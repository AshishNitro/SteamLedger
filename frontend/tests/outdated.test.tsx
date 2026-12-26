import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Column, DeviationDetail, Run } from "../src/api/types";
import { openApp } from "./app";

/** Opens the app and changes one answer of the mock API before the app sees it. */
function openWithChange<T>(address: string, path: string, change: (answer: T) => T) {
  const app = openApp(address, (call) => {
    if (call.method !== "GET" || call.path !== path) return undefined;
    const { json } = app.server.respond("GET", new URL(`http://mock${path}`), Buffer.alloc(0));
    return Response.json(change(JSON.parse(json ?? "null")));
  });
}

const deleteFirstFile = (run: Run): Run => ({
  ...run,
  files: run.files.map((file, index) => ({ ...file, deleted: index === 0 })),
});

test("a deviation from an older analysis says so and leads to the newest one", async () => {
  openWithChange<DeviationDetail>("/columns/c1/deviations/d2", "/api/deviations/d2", (deviation) => ({
    ...deviation, column: { ...deviation.column, latest_run_id: "newer" },
  }));
  expect(await screen.findByText(/^This result is from an older analysis\./)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Go to the newest analysis" }).getAttribute("href")).toBe("/columns/c1/deviations");
});

test("a deviation from the newest analysis has no such notice", async () => {
  openApp("/columns/c1/deviations/d2");
  await screen.findByRole("button", { name: "Save conclusion" });
  expect(screen.queryByText(/older analysis/)).toBeNull();
});

test("an analysis that used a deleted file asks for a new run", async () => {
  openWithChange<Run[]>("/columns/c1/deviations", "/api/columns/c1/runs", (runs) => runs.map(deleteFirstFile));
  expect(await screen.findByText(/^A file was deleted after this run\. .*Run it again\./)).toBeTruthy();
});

test("a file that arrived after the analysis asks for a new run", async () => {
  openWithChange<Column>("/columns/c1/deviations", "/api/columns/c1", (column) => ({
    ...column, setup: { ...column.setup, files_imported: column.setup.files_imported + 1 },
  }));
  expect(await screen.findByText("A file was imported after this run. Run it again.")).toBeTruthy();
});

test("rules that were approved after the analysis ask for a new run", async () => {
  const { server } = openApp("/columns/c1/deviations");
  server.respond("POST", new URL("http://mock/api/rules/rules-1/approve"), Buffer.alloc(0));
  expect(await screen.findByText("The rules were approved after this run. Run it again.")).toBeTruthy();
});

test("an event or a column setting that changed after the analysis asks for a new run", async () => {
  const { server } = openApp("/columns/c1/deviations");
  const send = (method: string, path: string, body: object) =>
    server.respond(method, new URL(`http://mock/api/columns/c1${path}`), Buffer.from(JSON.stringify(body)));
  send("POST", "/events", { type: "shutdown", start_local: "2026-08-05T00:00", end_local: "2026-08-12T00:00" });
  send("PATCH", "", { grades: [{ name: "Standard", min_purity: 99.6 }, { name: "High purity", min_purity: 99.85 }] });
  expect(
    await screen.findByText("The events changed after this run. The column settings changed after this run. Run it again."),
  ).toBeTruthy();
});

test("the file list of an analysis names the deleted file", async () => {
  openWithChange<DeviationDetail>("/columns/c1/deviations/d2", "/api/deviations/d2", (deviation) => ({
    ...deviation, run: deleteFirstFile(deviation.run),
  }));
  const deleted = await screen.findAllByText(/deleted later/);
  expect(deleted.map((entry) => entry.textContent)).toEqual([expect.stringContaining("c201_historian_may_oct.csv")]);
});

test("data quality from a full analysis also says when the tag mapping changed", async () => {
  openWithChange<Run[]>("/columns/c1/quality", "/api/columns/c1/runs", (runs) => runs.map((run) => ({ ...run, mapping_version: 0 })));
  expect(await screen.findByText(/The tag mapping changed after this run\. Run it again\./)).toBeTruthy();
});

test("without a result, the app does not ask for tags while a file is in progress", async () => {
  openWithChange<Column>("/columns/c1/deviations", "/api/columns/c1", (column) => ({
    ...column, latest_run_id: null, setup: { ...column.setup, files_pending: 1, can_analyze: false },
  }));
  expect(await screen.findByText("Wait until every file is imported or deleted. Then run the analysis.")).toBeTruthy();
  expect(screen.queryByText(/still need a tag/)).toBeNull();
});
