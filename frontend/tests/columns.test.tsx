import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { openApp } from "./app";

const valueOf = (row: HTMLElement, label: string) => within(row).getByText(label).nextElementSibling?.textContent;
const columnRow = async (name: string) => (await screen.findByRole("link", { name })).closest("li") as HTMLElement;
const linksIn = (area: HTMLElement) =>
  within(area).getAllByRole("link").map((link) => [link.textContent, link.getAttribute("href")]);

test("the column list shows the data note and the counts of the latest analysis", async () => {
  openApp("/");
  const row = await columnRow("C-201");
  expect(within(row).getByText("Simulated data")).toBeTruthy();
  expect(valueOf(row, "Watch items")).toBe("2");
  expect(valueOf(row, "Off-spec warnings")).toBe("1");
});

test("the column list says why a column needs attention, with a link to the place", async () => {
  openApp("/");
  expect(linksIn(await columnRow("C-201"))).toContainEqual(["Review 4 deviations", "/columns/c1/deviations"]);
  const unfinished = await columnRow("Mini-plant K1");
  expect(linksIn(unfinished)).toContainEqual(["Correct or delete 1 failed file", "/columns/c2/import#failed"]);
  expect(linksIn(unfinished)).toContainEqual(["Choose tags for 5 required measurements", "/columns/c2/tags"]);
});

test("a column without an analysis says so once and shows no count", async () => {
  openApp("/");
  const row = await columnRow("Mini-plant K1");
  expect(within(row).getAllByText(/No result yet/)).toHaveLength(1);
  expect(within(row).queryByText("Off-spec warnings")).toBeNull();
});

test.each(["import", "tags", "quality", "events", "deviations", "method"])(
  "%s says what is left before the first analysis",
  async (step) => {
    openApp(`/columns/c2/${step}`);
    const left = await screen.findByRole("region", { name: "Before the first analysis" });
    expect(linksIn(left)).toContainEqual(["Choose tags for 5 required measurements", "/columns/c2/tags"]);
  },
);

test("a column with a result does not show the list of open setup points", async () => {
  openApp("/columns/c1/tags");
  await screen.findByRole("heading", { level: 1 });
  expect(screen.queryByRole("region", { name: "Before the first analysis" })).toBeNull();
});

test("a new column with two grades is saved, and an empty steam cost has a clear effect", async () => {
  const { calls } = openApp("/");
  await userEvent.click(await screen.findByRole("button", { name: "Add column" }));
  const dialog = within(screen.getByRole("dialog", { name: "Add a column to Rheinwerk" }));
  expect(dialog.getByText(/^If you leave it empty, the app shows excess steam in tonnes, without a value in money\./)).toBeTruthy();
  expect(dialog.queryByLabelText("Grade at the start of the data")).toBeNull();

  await userEvent.type(dialog.getByLabelText("Column name"), "C-300");
  await userEvent.type(dialog.getByLabelText("Product"), "Ethanol");
  await userEvent.selectOptions(dialog.getByLabelText("Plant time zone"), "Europe/Berlin");
  await userEvent.type(dialog.getByLabelText("Grade 1 name"), "Fuel");
  await userEvent.type(dialog.getByLabelText("Grade 1 lowest purity in weight percent"), "0.99");
  expect(dialog.getByText("0.99 wt% is very low. For 99%, enter 99.")).toBeTruthy();
  await userEvent.clear(dialog.getByLabelText("Grade 1 lowest purity in weight percent"));
  await userEvent.type(dialog.getByLabelText("Grade 1 lowest purity in weight percent"), "99");
  expect(dialog.queryByText(/is very low/)).toBeNull();
  await userEvent.click(dialog.getByRole("button", { name: "Add grade" }));
  await userEvent.type(dialog.getByLabelText("Grade 2 name"), "Pharma");
  await userEvent.type(dialog.getByLabelText("Grade 2 lowest purity in weight percent"), "99.9");
  await userEvent.selectOptions(dialog.getByLabelText("Grade at the start of the data"), "Pharma");
  await userEvent.click(dialog.getByRole("button", { name: "Create column" }));

  await screen.findByRole("heading", { level: 1, name: "Import" });
  const saved = calls.find(({ method, path }) => method === "POST" && path === "/api/sites/s1/columns");
  expect(JSON.parse(saved?.body ?? "")).toMatchObject({
    name: "C-300", steam_cost_per_t: null, currency: null, initial_grade: "Pharma",
    grades: [{ name: "Fuel", min_purity: 99 }, { name: "Pharma", min_purity: 99.9 }],
  });
});

test("a grade that gets a new name warns about the events that use the old one", async () => {
  openApp("/columns/c1/tags");
  await userEvent.click(await screen.findByRole("button", { name: "Column settings" }));
  const name = screen.getByLabelText("Grade 2 name");
  await userEvent.type(name, " A");
  expect(screen.getByText(/^Events that change to High purity will not match a grade any more\./)).toBeTruthy();
});

test("the Back button and a reload do not delete the input of a dialog without a question", async () => {
  const { router } = openApp("/");
  await userEvent.click(await screen.findByRole("link", { name: "C-201" }));
  await userEvent.click(await screen.findByRole("button", { name: "Column settings" }));
  const reload = () => fireEvent(window, new Event("beforeunload", { cancelable: true }));
  expect(reload()).toBe(true);
  await userEvent.type(screen.getByLabelText("Grade 2 name"), " A");
  expect(reload()).toBe(false);

  const back = () => act(() => router.navigate(-1));
  await back();
  await userEvent.click(screen.getByRole("button", { name: "Keep editing" }));
  expect(screen.getByLabelText<HTMLInputElement>("Grade 2 name").value).toBe("High purity A");
  await back();
  await userEvent.click(screen.getByRole("button", { name: "Discard input" }));
  expect(await screen.findByRole("button", { name: "Add site" })).toBeTruthy();
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a dialog does not close with unsaved input until the user agrees", async () => {
  openApp("/");
  await userEvent.click(await screen.findByRole("button", { name: "Add site" }));
  const name = screen.getByLabelText("Site name");
  expect(document.activeElement).toBe(name);
  await userEvent.type(name, "Leuna");
  await userEvent.click(screen.getByRole("button", { name: "Close" }));
  await userEvent.click(screen.getByRole("button", { name: "Keep editing" }));
  expect(screen.getByLabelText<HTMLInputElement>("Site name").value).toBe("Leuna");
  await userEvent.click(screen.getByRole("button", { name: "Close" }));
  await userEvent.click(screen.getByRole("button", { name: "Discard input" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("a column can be deleted after confirmation", async () => {
  const { calls } = openApp("/");
  await screen.findByRole("link", { name: "C-201" });
  await userEvent.click(screen.getByRole("button", { name: "Delete column C-201" }));
  const dialog = within(screen.getByRole("dialog", { name: "Delete this column?" }));
  expect(dialog.getByText(/removes C-201/)).toBeTruthy();
  await userEvent.click(dialog.getByRole("button", { name: "Delete column" }));
  await waitFor(() => expect(screen.queryByRole("link", { name: "C-201" })).toBeNull());
  expect(calls).toContainEqual({ method: "DELETE", path: "/api/columns/c1", body: "" });
});

test("a site can be deleted after confirmation", async () => {
  const { calls } = openApp("/");
  await screen.findByRole("heading", { name: "Rheinwerk" });
  await userEvent.click(screen.getByRole("button", { name: "Delete site Rheinwerk" }));
  const dialog = within(screen.getByRole("dialog", { name: "Delete this site?" }));
  expect(dialog.getByText(/removes Rheinwerk and all 2 columns/)).toBeTruthy();
  await userEvent.click(dialog.getByRole("button", { name: "Delete site" }));
  await waitFor(() => expect(screen.queryByRole("heading", { name: "Rheinwerk" })).toBeNull());
  expect(calls).toContainEqual({ method: "DELETE", path: "/api/sites/s1", body: "" });
});
