import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Run } from "../src/api/types";
import { openApp } from "./app";

test("while an analysis runs, the earlier result stays, and the end is reported", async () => {
  openApp("/columns/c1/deviations");
  await screen.findByRole("region", { name: "5 to investigate" });
  await userEvent.click(screen.getByRole("button", { name: "Run analysis again" }));
  expect(await screen.findByText(/^The analysis is (waiting to start|running)\.$/)).toBeTruthy();
  expect(screen.getByText(/The last run took 9 s\. Until this one is finished, you see the earlier result\./)).toBeTruthy();
  expect(screen.getByRole("region", { name: "5 to investigate" })).toBeTruthy();
  // The step list shows it on every other screen.
  expect(screen.getByRole("link", { name: /Deviations.*Running/ })).toBeTruthy();

  await screen.findByText("The analysis is finished.", {}, { timeout: 9000 });
  expect(await screen.findByRole("region", { name: "5 to investigate" })).toBeTruthy();
  expect(screen.queryByText("No analysis yet")).toBeNull();
}, 15_000);

test("a failed analysis says that the result is older, and gives its date", async () => {
  const { server } = openApp("/columns/c1/deviations", ({ method, path }) => {
    if (method !== "GET" || path !== "/api/columns/c1/runs") return undefined;
    const { json } = server.respond("GET", new URL(`http://mock${path}`), Buffer.alloc(0));
    const [run]: Run[] = JSON.parse(json ?? "[]");
    const failed = { ...run, id: "failed", status: "failed", error: "At least two readings are needed.", summary: null };
    return Response.json([failed, run]);
  });
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The last run failed. You see the result of an earlier run.");
  expect(alert.textContent).toContain("At least two readings are needed.");
  expect(screen.getByText(/^This result is from 21 Dec 2026, 11:02/).textContent).toContain("data from 1 May 2026 to 1 Nov 2026");
});

test("a run button that does not work says why", async () => {
  openApp("/columns/c2/deviations");
  const button = await screen.findByRole<HTMLButtonElement>("button", { name: "Run analysis" });
  expect(button.disabled).toBe(true);
  expect(screen.getByText(/^5 required measurements without a tag\./)).toBeTruthy();
  await waitFor(() => expect(screen.getByRole("link", { name: "Go to tags" })).toBeTruthy());
});
