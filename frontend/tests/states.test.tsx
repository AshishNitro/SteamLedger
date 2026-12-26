import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";
import { openApp } from "./app";

const badGateway = () => new Response("<h1>502 Bad Gateway</h1>", { status: 502, headers: { "Content-Type": "text/html" } });

test.each(["import", "tags", "quality", "events", "deviations", "deviations/d2", "method"])(
  "the note about the data source is visible on %s",
  async (step) => {
    openApp(`/columns/c1/${step}`);
    await screen.findByRole("heading", { level: 1 });
    expect(screen.getByText("Simulated data")).toBeTruthy();
  },
);

describe("errors", () => {
  test("a server that is down is reported within 3 seconds", async () => {
    const { calls } = openApp("/columns/c1/tags", badGateway);
    const alert = await screen.findByRole("alert", {}, { timeout: 3000 });
    expect(alert.textContent).toContain("The server is not ready. Wait a moment, then try again.");
    expect(calls.filter(({ path }) => path === "/api/auth/me")).toHaveLength(2);
  });

  test("a refused request is not repeated", async () => {
    const { calls } = openApp("/columns/unknown/tags");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("This column does not exist, or you cannot open it.");
    expect(calls.filter(({ path }) => path === "/api/columns/unknown")).toHaveLength(1);
  });

  test("Try again loads the screen after the server recovers", async () => {
    let down = true;
    openApp("/columns/c1/events", ({ path }) => (down && path.endsWith("/events") ? badGateway() : undefined));
    await screen.findByText("The app could not load the events.");
    down = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Planned inspection")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("an ended session goes to the login screen", async () => {
    const loggedOut = () => Response.json({ code: "login", message: "Log in to continue.", details: [] }, { status: 401 });
    openApp("/columns/c1/events", ({ path }) => (path.endsWith("/events") ? loggedOut() : undefined));
    expect(await screen.findByRole("button", { name: "Log in" })).toBeTruthy();
  });
});

describe("empty states say what to do next", () => {
  const empty = (path: string) => (call: { path: string }) => (call.path.endsWith(path) ? Response.json([]) : undefined);

  test("no sites", async () => {
    openApp("/", empty("/api/sites"));
    expect(await screen.findByText(/^A site is one plant\. Add a site/)).toBeTruthy();
  });

  test("no events", async () => {
    openApp("/columns/c1/events", empty("/events"));
    expect(await screen.findByText(/^No events yet\. Without shutdowns and grade changes/)).toBeTruthy();
  });

  test("no analysis, although the mapping is complete", async () => {
    openApp("/columns/c1/deviations", empty("/runs"));
    expect(await screen.findByRole("region", { name: "No analysis yet" })).toBeTruthy();
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Run analysis" }).disabled).toBe(false);
  });
});
