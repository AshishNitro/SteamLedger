import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { openApp } from "./app";

const change = async (label: string, value: string) => {
  const input = await screen.findByLabelText<HTMLInputElement>(label);
  await userEvent.clear(input);
  await userEvent.type(input, value);
};

const openEditor = async () => userEvent.click(await screen.findByRole("button", { name: "Edit rules" }));

test("rules cannot be approved while someone changes them", async () => {
  openApp("/columns/c1/method");
  expect(await screen.findByRole("button", { name: "Approve version 1" })).toBeTruthy();
  await openEditor();
  expect(screen.queryByRole("button", { name: "Approve version 1" })).toBeNull();
});

test("a change shows the allowed range and the value before", async () => {
  openApp("/columns/c1/method");
  await openEditor();
  await change("Similar feed flow", "15");
  const help = screen.getByLabelText("Similar feed flow").closest("div, fieldset")?.textContent ?? "";
  const rule = screen.getByText(/Before: 10\./).closest("small")?.textContent;
  expect(help + rule).toMatch(/From [\d.]+ to [\d.]+ %\. Before: 10\./);
  expect(screen.getByRole("status").textContent).toBe("Changed: Similar feed flow.");
});

test("after new rules, says that the deviations need a new analysis and that nobody approved the new version", async () => {
  openApp("/columns/c1/method");
  await openEditor();
  await change("Similar feed flow", "15");
  await userEvent.click(screen.getByRole("button", { name: "Save as version 2" }));

  const title = await screen.findByText("Version 2 is not approved by an engineer.");
  expect(title.parentElement?.textContent).not.toContain("starting values");
  expect(title.parentElement?.textContent).toContain("The newest analysis does not use this yet.");
  expect(screen.getByRole("link", { name: "Run the analysis again" })).toBeTruthy();
});

test("a failed save keeps the new limits, and leaving gives a warning", async () => {
  openApp("/columns/c1/method", ({ method, path }) =>
    method !== "GET" && path === "/api/columns/c1/rules"
      ? Response.json({ code: "x", message: "The database is busy.", details: [] }, { status: 500 })
      : undefined,
  );
  await openEditor();
  await change("Similar feed flow", "15");
  await userEvent.click(screen.getByRole("button", { name: "Save as version 2" }));
  expect((await screen.findByRole("alert")).textContent).toContain("The rules were not saved.");
  expect(screen.getByLabelText<HTMLInputElement>("Similar feed flow").value).toBe("15");

  await userEvent.click(screen.getByRole("link", { name: /^Events/ }));
  const warning = await screen.findByRole("dialog");
  expect(warning.textContent).toContain("Your changes of the rules are not saved.");
  await userEvent.click(within(warning).getByRole("button", { name: "Stay on this page" }));
  expect(screen.getByLabelText<HTMLInputElement>("Similar feed flow").value).toBe("15");
});
