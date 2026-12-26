import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { TagList } from "../src/api/types";
import { openApp } from "./app";

const confirm = () => screen.getByRole<HTMLButtonElement>("button", { name: "Confirm mapping" });
const acceptAll = async () => userEvent.click(await screen.findByRole("button", { name: /^Accept \d+ suggestions$/ }));
const rowOf = (tag: string) => within(screen.getByLabelText(`Meaning of ${tag}`).closest("tr") as HTMLElement);

test("a mapping without a required tag can be confirmed, but the analysis stays blocked and names what is missing", async () => {
  openApp("/columns/c2/tags");
  await userEvent.click(await screen.findByRole("button", { name: "Use reflux flow in kg/h" }));
  expect(screen.getByText(/^You can confirm now and run data checks\. The steam analysis needs every required measurement/)).toBeTruthy();
  await userEvent.click(confirm());
  expect(await screen.findByText(/^Version 1, confirmed by/)).toBeTruthy();

  await userEvent.click(screen.getByRole("link", { name: /^Deviations/ }));
  const blocked = await screen.findByRole("region", { name: "No analysis yet" });
  expect(within(blocked).getAllByRole("listitem").map((entry) => entry.textContent)).toEqual([
    "Reboiler steam flow", "Column pressure", "Top temperature", "Bottom temperature", "Distillate purity",
  ]);
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Run analysis" }).disabled).toBe(true);
});

test("a meaning without a unit cannot be confirmed, and the message leads to its row", async () => {
  const { calls } = openApp("/columns/c2/tags");
  await acceptAll();
  await userEvent.selectOptions(screen.getByLabelText("Unit of PI-2102.PV"), "");
  expect(rowOf("PI-2102.PV").getByText("Choose a unit.")).toBeTruthy();
  expect(confirm().disabled).toBe(true);
  await userEvent.click(screen.getByRole("button", { name: "Go to PI-2102.PV" }));
  expect(document.activeElement).toBe(screen.getByLabelText("Unit of PI-2102.PV"));

  await userEvent.selectOptions(screen.getByLabelText("Unit of PI-2102.PV"), "bar");
  await userEvent.click(confirm());
  await screen.findByText(/^Version 1, confirmed by/);
  const saved = calls.find(({ method }) => method === "PUT");
  expect(JSON.parse(saved?.body ?? "").items).toContainEqual({ tag_id: 6, meaning: "column_pressure", unit: "bar" });
});

test("each tag shows its usual value in the chosen unit and in the unit of the app", async () => {
  openApp("/columns/c1/tags");
  await screen.findByLabelText("Meaning of FI-2101.PV");
  expect(rowOf("FI-2101.PV").getByText(/^Usual [\d,]+ kg\/h = [\d.]+ t\/h$/)).toBeTruthy();
  expect(rowOf("PI-2102.PV").getByText(/^Usual 1\.1\d bar$/)).toBeTruthy();
  expect(rowOf("DIST_MEOH").getByText("Range 99.50 to 99.95 wt%")).toBeTruthy();
});

test("a value that does not fit its unit is marked before the user confirms", async () => {
  openApp("/columns/c1/tags");
  await screen.findByLabelText("Unit of PI-2102.PV");
  expect(screen.queryByText(/^Check these values first/)).toBeNull();

  await userEvent.selectOptions(screen.getByLabelText("Unit of PI-2102.PV"), "mbar");
  expect(rowOf("PI-2102.PV").getByText(/^0\.0011\d bar absolute is unusual here\. Check the unit\.$/)).toBeTruthy();
  await userEvent.selectOptions(screen.getByLabelText("Unit of FI-2101.PV"), "t/h");
  expect(rowOf("FI-2101.PV").getByText("The file says kg/h, but you chose t/h.")).toBeTruthy();
  expect(rowOf("FI-2101.PV").getByText(/^Feed is about .* but distillate plus bottoms is about /)).toBeTruthy();
  expect(screen.getByText(/^Check these values first/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Go to PI-2102.PV" })).toBeTruthy();
  expect(confirm().disabled).toBe(false);
});

test("a confirmed unit that does not fit stays an open point outside the tag list", async () => {
  openApp("/columns/c1/tags");
  await userEvent.selectOptions(await screen.findByLabelText("Unit of FI-2101.PV"), "lb/h");
  await userEvent.click(confirm());
  expect(await screen.findByText(/^Version 2, confirmed by/)).toBeTruthy();
  await userEvent.click(screen.getByRole("link", { name: /^Events/ }));
  await screen.findByRole("heading", { level: 1, name: "Events" });
  expect(screen.getByRole("link", { name: /^Tags/ }).textContent).toContain("1 to check");
});

test("an exchange of distillate and reflux shows in the material balance", async () => {
  openApp("/columns/c1/tags");
  await userEvent.selectOptions(await screen.findByLabelText("Meaning of FI-2102.PV"), "");
  expect(screen.queryByText(/^Feed is about/)).toBeNull();
  await userEvent.selectOptions(screen.getByLabelText("Meaning of FI-2104.PV"), "distillate_flow");
  expect(rowOf("FI-2101.PV").getByText(/^Feed is about/)).toBeTruthy();
});

test("the user cannot leave with unsaved choices by accident", async () => {
  openApp("/columns/c2/tags");
  await userEvent.click(await screen.findByRole("button", { name: "Use reflux flow in kg/h" }));
  await userEvent.click(screen.getByRole("link", { name: /^Import/ }));
  await userEvent.click(within(screen.getByRole("dialog", { name: "Leave without saving?" })).getByRole("button", { name: "Stay on this page" }));
  expect(screen.getByLabelText<HTMLSelectElement>("Meaning of FI-2104.PV").value).toBe("reflux_flow");

  await userEvent.click(screen.getByRole("link", { name: /^Import/ }));
  await userEvent.click(screen.getByRole("button", { name: "Leave without saving" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Import" })).toBeTruthy();
});

test("a required laboratory result without any laboratory tag leads to the import", async () => {
  const { server } = openApp("/columns/c2/tags", ({ method, path }) => {
    if (method !== "GET" || path !== "/api/columns/c2/tags") return undefined;
    const { json } = server.respond("GET", new URL("http://mock/api/columns/c2/tags"), Buffer.alloc(0));
    const list: TagList = JSON.parse(json ?? "null");
    return Response.json({ ...list, tags: list.tags.filter((tag) => tag.source === "historian") });
  });
  const link = await screen.findByRole("link", { name: "Import laboratory results first" });
  expect(link.getAttribute("href")).toBe("/columns/c2/import");
});

test("a mapping that someone else changed is not replaced, and the unsaved choices stay on top of the new one", async () => {
  const { calls, server } = openApp("/columns/c2/tags");
  await userEvent.click(await screen.findByRole("button", { name: "Use reflux flow in kg/h" }));
  const colleague = { base_version: null, items: [{ tag_id: 1, meaning: "feed_flow", unit: "t/h" }] };
  server.respond("PUT", new URL("http://mock/api/columns/c2/mapping"), Buffer.from(JSON.stringify(colleague)));

  const loads = () => calls.filter(({ path }) => path === "/api/columns/c2").length;
  const before = loads();
  fireEvent(window, new Event("visibilitychange"));
  await waitFor(() => expect(loads()).toBeGreaterThan(before));
  expect(screen.getByText("Nobody has confirmed a mapping yet.")).toBeTruthy();

  await userEvent.click(confirm());
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Someone changed the tags after you opened this page.");
  expect(screen.getByText("Nobody has confirmed a mapping yet.")).toBeTruthy();

  await userEvent.click(within(alert).getByRole("button", { name: "Load the new tags and keep my changes" }));
  expect(await screen.findByText(/^Version 1, confirmed by/)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByLabelText<HTMLSelectElement>("Unit of FI-2101.PV").value).toBe("t/h");
  expect(screen.getByLabelText<HTMLSelectElement>("Meaning of FI-2104.PV").value).toBe("reflux_flow");
  await userEvent.click(confirm());
  expect(await screen.findByText(/^Version 2, confirmed by/)).toBeTruthy();
  const saved = calls.filter(({ method }) => method === "PUT").map(({ body }) => JSON.parse(body).base_version);
  expect(saved).toEqual([null, 1]);
});

test("one meaning cannot belong to two tags", async () => {
  openApp("/columns/c2/tags");
  await userEvent.selectOptions(await screen.findByLabelText("Meaning of FI-2104.PV"), "feed_flow");
  expect(confirm().disabled).toBe(true);
  expect(screen.getByText("Correct these rows first:")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Go to FI-2104.PV" })).toBeTruthy();
});
