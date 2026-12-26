import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { MockServer } from "../mock/server.ts";
import { openApp } from "./app";

const region = (name: string | RegExp) => screen.findByRole("region", { name });

test("an off-spec case shows the result, its limit, and the sample time at the plant", async () => {
  openApp("/columns/c1/deviations/d7");
  expect(await screen.findByRole("heading", { level: 1, name: "High steam while product is off-spec" })).toBeTruthy();
  const why = await region("Why this is listed");
  expect(why.textContent).toContain("Investigate");
  expect(why.textContent).toContain("The product was below its limit.");
  expect(why.textContent).toMatch(/99\.4\d wt%, below the limit of 99\.50 wt%/);
  // The last sample is at 12:00 UTC, which is 14:00 in Berlin.
  expect(why.textContent).toContain("Sample from 20 Oct 2026, 14:00");
});

test("an off-spec case compares steam per tonne of feed, also in the table of earlier periods", async () => {
  openApp("/columns/c1/deviations/d7");
  const earlier = await region(/comparable periods$/);
  expect(within(earlier).getByRole("columnheader", { name: "Specific steam, t/t feed" })).toBeTruthy();
  const first = within(earlier).getAllByRole("row")[1];
  const steamPerFeed = Number(first && within(first).getAllByRole("cell")[1]?.textContent);
  expect(steamPerFeed).toBeGreaterThan(0.4);
  expect(steamPerFeed).toBeLessThan(0.6);
});

test("a partly off-spec case names the share", async () => {
  openApp("/columns/c1/deviations/d4");
  expect((await region("Why this is listed")).textContent).toContain("8% of the product was off-spec");
});

test("an on-spec case does not mention off-spec product", async () => {
  openApp("/columns/c1/deviations/d2");
  expect((await region("Why this is listed")).textContent).not.toContain("off-spec");
});

test("the checks are a list of what to look at next", async () => {
  openApp("/columns/c1/deviations/d2");
  const checks = await region("What to check");
  expect(within(checks).getAllByRole("listitem")).toHaveLength(3);
});

test("without a valid laboratory result, says that quality is unknown", async () => {
  const server = new MockServer();
  server.loggedIn = true;
  const { json } = server.respond("GET", new URL("http://mock/api/deviations/d2"), Buffer.from(""));
  const withoutResult = { ...JSON.parse(json ?? ""), purity: null, purity_sampled_at: null };
  openApp("/columns/c1/deviations/d2", ({ path }) =>
    path === "/api/deviations/d2" ? Response.json(withoutResult) : undefined,
  );
  const why = await region("Why this is listed");
  expect(why.textContent).toContain("Quality is unknown");
  expect(why.textContent).toContain("99.50 wt%");
});

test("the first view gives the state of the conclusion and the way back", async () => {
  openApp("/columns/c1/deviations/d2");
  const state = await screen.findByText("Conclusion", { selector: "dt" });
  expect(state.parentElement?.textContent).toContain("To review");
  expect(screen.getByRole("link", { name: "Write a conclusion" }).getAttribute("href")).toBe("#conclusion");
  expect(screen.getByRole("link", { name: "Back to all deviations" })).toBeTruthy();
});

test("says with how many earlier periods the app compared the deviation", async () => {
  openApp("/columns/c1/deviations/d2");
  expect((await region("Why this is listed")).textContent).toContain("18 stable periods here against 53 comparable earlier periods");
});

test("the trends can show only the deviation or more days around it", async () => {
  const { calls } = openApp("/columns/c1/deviations/d2");
  await userEvent.selectOptions(await screen.findByLabelText("Time shown"), "Only this deviation");
  const trends = await region("Trends");
  expect(await within(trends).findByRole("heading", { name: "Not used in the time shown" })).toBeTruthy();
  expect(within(trends).getByRole("checkbox", { name: "Show all 13 measurements" })).toBeTruthy();
  expect(calls.filter(({ path }) => path === "/api/deviations/d2/trends")).toHaveLength(2);
});
