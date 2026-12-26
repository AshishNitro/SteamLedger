import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Column } from "../src/api/types";
import { openApp } from "./app";

const enterTimes = (start: string, end: string) => {
  fireEvent.input(screen.getByLabelText("Start"), { target: { value: start } });
  fireEvent.input(screen.getByLabelText("End"), { target: { value: end } });
};
const addEvent = async () => userEvent.click(await screen.findByRole("button", { name: "Add event" }));

test("the form repeats the times in words, and a saved event asks for a new analysis", async () => {
  const { calls } = openApp("/columns/c1/events");
  await addEvent();
  enterTimes("2026-06-03T08:00", "2026-06-03T20:30");
  expect(screen.getByText("12.5 h, 3 Jun 2026, 08:00 to 3 Jun 2026, 20:30.")).toBeTruthy();
  await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Add event" }));

  expect(await screen.findByText(/^The last analysis does not include every change\./)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Run the analysis again" }).getAttribute("href")).toBe("/columns/c1/deviations");
  const saved = calls.find(({ method }) => method === "POST");
  expect(JSON.parse(saved?.body ?? "")).toMatchObject({ type: "shutdown", start_local: "2026-06-03T08:00", end_local: "2026-06-03T20:30" });
});

test("the request for a new analysis is still there after a reload, and goes away when the change is undone", async () => {
  const { server } = openApp("/columns/c1/events");
  const added = { type: "shutdown", start_local: "2026-08-05T00:00", end_local: "2026-08-12T00:00", description: "Boiler test" };
  server.respond("POST", new URL("http://mock/api/columns/c1/events"), Buffer.from(JSON.stringify(added)));
  expect(await screen.findByText(/^The last analysis does not include/)).toBeTruthy();

  const row = (await screen.findByText("Boiler test")).closest("tr") as HTMLElement;
  await userEvent.click(within(row).getByRole("button", { name: "Delete" }));
  await userEvent.click(screen.getByRole("button", { name: "Delete event" }));
  await waitFor(() => expect(screen.queryByText(/^The last analysis does not include/)).toBeNull());
});

test("a wrong year or an exchanged start and end is visible before saving", async () => {
  openApp("/columns/c1/events");
  await addEvent();
  enterTimes("2025-06-03T08:00", "2025-06-03T20:00");
  expect(screen.getByText(/^This event is outside the imported data \(1 May 2026 to 1 Nov 2026\)\./)).toBeTruthy();
  enterTimes("2026-06-03T08:00", "2026-06-02T20:00");
  expect(screen.getByText("The end must be later than the start.")).toBeTruthy();
});

test("a grade change in a column with one grade says where to add the new grade", async () => {
  const { server } = openApp("/columns/c1/events", ({ method, path }) => {
    if (method !== "GET" || path !== "/api/columns/c1") return undefined;
    const { json } = server.respond("GET", new URL("http://mock/api/columns/c1"), Buffer.alloc(0));
    const column: Column = JSON.parse(json ?? "null");
    return Response.json({ ...column, grades: column.grades.slice(0, 1) });
  });
  await addEvent();
  await userEvent.selectOptions(screen.getByLabelText("Type"), "grade_change");
  expect(screen.getByText(/^This column has only one grade\. Add the new grade in the column settings first\./)).toBeTruthy();
});

test("the question before a deletion says what the event did", async () => {
  openApp("/columns/c1/events");
  const deleteRow = async (text: string) => {
    const row = (await screen.findByText(text)).closest("tr") as HTMLElement;
    await userEvent.click(within(row).getByRole("button", { name: "Delete" }));
  };
  await deleteRow("Planned inspection");
  expect(screen.getByText(/^The next analysis will use the data from 25 May 2026, 00:00 to 28 May 2026, 06:00 as normal operation\./)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Keep event" }));
  await deleteRow("Campaign 2");
  expect(screen.getByText(/The app will also assume that the grade did not change to High purity\./)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Keep event" }));
  await deleteRow("Feed pump seal");
  expect(screen.getByText("The event goes away from the charts. Results do not change.")).toBeTruthy();
});
