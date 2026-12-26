import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { openApp } from "./app";

test("an ended session keeps the page and its unsaved input until the same user logs in again", async () => {
  const { server } = openApp("/columns/c2/tags");
  await userEvent.selectOptions(await screen.findByLabelText("Meaning of FI-2104.PV"), "reflux_flow");
  server.loggedIn = false;
  await userEvent.click(screen.getByRole("button", { name: "Confirm mapping" }));

  await screen.findByRole("dialog", { name: "Log in again" });
  expect(screen.queryByLabelText("Email")).toBeNull();
  await userEvent.type(screen.getByLabelText("Password"), "demo");
  await userEvent.click(screen.getByRole("button", { name: "Log in" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.getByLabelText<HTMLSelectElement>("Meaning of FI-2104.PV").value).toBe("reflux_flow");
  await userEvent.click(screen.getByRole("button", { name: "Confirm mapping" }));
  expect(await screen.findByText(/^Version 1, confirmed by/)).toBeTruthy();
});

test("Log out goes to the login screen", async () => {
  openApp("/columns/c1/events");
  await userEvent.click(await screen.findByRole("button", { name: "Log out" }));
  expect(await screen.findByLabelText("Email")).toBeTruthy();
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a visitor without a session goes to the login screen", async () => {
  const loggedOut = () => Response.json({ code: "login", message: "Log in to continue.", details: [] }, { status: 401 });
  openApp("/columns/c1/events", ({ path }) => (path === "/api/auth/me" ? loggedOut() : undefined));
  expect(await screen.findByLabelText("Email")).toBeTruthy();
});
