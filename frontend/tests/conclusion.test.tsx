import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { openApp } from "./app";

const reviewPath = "/api/deviations/d2/review";

test("a comment alone is not a conclusion", async () => {
  const { calls } = openApp("/columns/c1/deviations/d2");
  await userEvent.type(await screen.findByLabelText("Comment"), "Looked at the meter.");
  await userEvent.click(screen.getByRole("button", { name: "Save conclusion" }));
  expect(calls.filter(({ path }) => path === reviewPath)).toHaveLength(0);
});

test("saves the conclusion, the comment, and the minutes, then shows who saved it", async () => {
  const { calls } = openApp("/columns/c1/deviations/d2");
  await userEvent.click(await screen.findByLabelText(/^Useful/));
  await userEvent.type(screen.getByLabelText("Comment"), "Condensate line checked.");
  await userEvent.type(screen.getByLabelText("Minutes you spent (optional)"), "25");
  await userEvent.click(screen.getByRole("button", { name: "Save conclusion" }));

  expect(await screen.findByText(/^Saved by Demo Engineer/)).toBeTruthy();
  const saved = calls.find(({ path }) => path === reviewPath);
  expect(JSON.parse(saved?.body ?? "")).toEqual({ conclusion: "useful", comment: "Condensate line checked.", minutes_spent: 25 });
});

test("after a conclusion, the next open item is one click away", async () => {
  openApp("/columns/c1/deviations/d2");
  await userEvent.click(await screen.findByLabelText(/^Useful/));
  expect(screen.queryByRole("link", { name: "Go to the next open item" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Save conclusion" }));

  const next = await screen.findByRole("link", { name: "Go to the next open item" });
  expect(await screen.findByText("3 still to review")).toBeTruthy();
  await userEvent.click(next);
  expect(await screen.findByRole("heading", { name: "Steam use 8.5% higher than comparable periods" })).toBeTruthy();
  // The form belongs to the new item.
  expect(screen.getByLabelText<HTMLInputElement>(/^Useful/).checked).toBe(false);
});

test("a space after the comment does not make a saved conclusion look unsaved", async () => {
  openApp("/columns/c1/deviations/d2");
  await userEvent.click(await screen.findByLabelText(/^Useful/));
  await userEvent.type(screen.getByLabelText("Comment"), "Trap is hot. ");
  await userEvent.click(screen.getByRole("button", { name: "Save conclusion" }));
  expect(await screen.findByText(/^Saved by Demo Engineer/)).toBeTruthy();
  expect(screen.queryByText(/Your changes are not saved/)).toBeNull();
});

test("leaving with an unsaved comment gives a warning, and the comment stays", async () => {
  openApp("/columns/c1/deviations/d2");
  await userEvent.type(await screen.findByLabelText("Comment"), "Trap is hot.");
  await userEvent.click(screen.getByRole("link", { name: "Next deviation" }));
  const warning = await screen.findByRole("dialog");
  expect(warning.textContent).toContain("Your conclusion for this deviation is not saved.");
  await userEvent.click(within(warning).getByRole("button", { name: /stay/i }));
  expect(screen.getByLabelText<HTMLTextAreaElement>("Comment").value).toBe("Trap is hot.");
});

test.each(["Stay on this page", "Leave without saving"])("“%s” does not save the conclusion", async (button) => {
  const { calls } = openApp("/columns/c1/deviations/d2");
  await userEvent.click(await screen.findByLabelText(/^Useful/));
  await userEvent.click(screen.getByRole("link", { name: "Next deviation" }));
  await userEvent.click(await screen.findByRole("button", { name: button }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(calls.filter(({ path }) => path === reviewPath)).toHaveLength(0);
});

test("a failed save keeps the text and says that nothing was saved", async () => {
  openApp("/columns/c1/deviations/d2", ({ path }) =>
    path === reviewPath ? Response.json({ code: "x", message: "The database is busy.", details: [] }, { status: 500 }) : undefined,
  );
  await userEvent.click(await screen.findByLabelText(/^Unclear/));
  await userEvent.type(screen.getByLabelText("Comment"), "Not enough data.");
  await userEvent.click(screen.getByRole("button", { name: "Save conclusion" }));

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The conclusion was not saved.");
  expect(alert.textContent).toContain("The database is busy.");
  expect(screen.getByLabelText<HTMLTextAreaElement>("Comment").value).toBe("Not enough data.");
  expect(screen.queryByText(/^Saved by/)).toBeNull();
});
