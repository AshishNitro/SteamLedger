import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { PlantFile } from "../src/api/types";
import { openApp } from "./app";
import { network } from "./network";

const fileRow = async (name: string) => {
  const row = (await screen.findByText(name)).closest("li");
  if (!row) throw new Error(`${name} is not in the list`);
  return within(row);
};

test("a file is deleted only after a confirmation that says what is lost", async () => {
  const { calls } = openApp("/columns/c1/import");
  const deletions = () => calls.filter(({ method }) => method === "DELETE");

  await userEvent.click((await fileRow("c201_lab.csv")).getByRole("button", { name: "Delete" }));
  const dialog = within(screen.getByRole("dialog", { name: "Delete this file?" }));
  expect(dialog.getByText(/^The app removes c201_lab\.csv and every value that came from it\./)).toBeTruthy();
  await userEvent.click(dialog.getByRole("button", { name: "Keep file" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(deletions()).toHaveLength(0);

  await userEvent.click((await fileRow("c201_lab.csv")).getByRole("button", { name: "Delete" }));
  await userEvent.click(screen.getByRole("button", { name: "Delete file" }));
  const row = await fileRow("c201_lab.csv");
  expect(await row.findByText("Deleting")).toBeTruthy();
  expect(row.queryByRole("button", { name: "Delete" })).toBeNull();
  expect(deletions()).toHaveLength(1);
  await expect.poll(() => screen.queryByText("c201_lab.csv"), { timeout: 5000 }).toBeNull();
});

test("a deletion that stopped is not shown as a failed import, and can be repeated", async () => {
  const stopped: Partial<PlantFile> = { status: "deleting", error: "The deletion stopped. Delete the file again." };
  const { server } = openApp("/columns/c1/import", ({ method, path }) => {
    if (method !== "GET" || path !== "/api/columns/c1/files") return undefined;
    const { json } = server.respond("GET", new URL("http://mock/api/columns/c1/files"), Buffer.alloc(0));
    const files: PlantFile[] = JSON.parse(json ?? "[]");
    return Response.json(files.map((file) => (file.name === "c201_lab.csv" ? { ...file, ...stopped } : file)));
  });
  const row = await fileRow("c201_lab.csv");
  expect(row.getByText("Not deleted")).toBeTruthy();
  expect(row.getByRole("alert").textContent).toContain("This file was not deleted.");
  expect(row.queryByText("This file was not imported.")).toBeNull();
  expect(row.getByRole("button", { name: "Delete" })).toBeTruthy();
});

const uploads = (calls: { method: string; path: string; body: string }[]) =>
  calls
    .filter(({ method }) => method === "POST")
    .map(({ body }) => ({
      name: /filename="([^"]+)"/.exec(body)?.[1],
      kind: /name="kind"\r\n\r\n(\w+)/.exec(body)?.[1],
      order: /name="date_order"\r\n\r\n(\w+)/.exec(body)?.[1],
    }));
const kindChoice = (name: RegExp) => screen.getByRole<HTMLInputElement>("radio", { name });
const picker = () => screen.getByLabelText<HTMLInputElement>(/choose files/);

test("a file that failed because of its date order is imported again with one click, and the failed one goes away", async () => {
  const { calls } = openApp("/columns/c2/import");
  await userEvent.click((await fileRow("lab_results.csv")).getByRole("button", { name: "Import again, day first (31/12/2026)" }));
  await expect.poll(() => uploads(calls)).toEqual([{ name: "lab_results.csv", kind: "lab", order: "day_first" }]);
  await expect.poll(() => calls.filter(({ method }) => method === "DELETE")).toHaveLength(1);
  await expect.poll(() => screen.getAllByText("lab_results.csv"), { timeout: 5000 }).toHaveLength(1);
  expect(screen.queryByText("This file was not imported.")).toBeNull();
});

test("the open point about a failed file leads to that file", async () => {
  const shown: string[] = [];
  vi.spyOn(Element.prototype, "scrollIntoView").mockImplementation(function (this: Element) {
    shown.push(this.textContent);
  });
  openApp("/columns/c2/events");
  await userEvent.click(await screen.findByRole("link", { name: "Correct or delete 1 failed file" }));
  await fileRow("lab_results.csv");
  expect(shown.at(-1)).toContain("lab_results.csv");
  expect(shown.at(-1)).not.toContain("mini_plant_b006.csv");
  await userEvent.click(screen.getByRole("link", { name: "Correct or delete 1 failed file" }));
  expect(shown.length).toBeGreaterThan(1);
  expect(shown.at(-1)).toContain("lab_results.csv");
});

test("a corrected file takes the place of the failed one and keeps its type", async () => {
  const { calls } = openApp("/columns/c2/import");
  const input = (await fileRow("lab_results.csv")).getByLabelText("Upload corrected file");
  await userEvent.upload(input, new File(["sample_time,test,value"], "lab_fixed.csv"));
  await expect.poll(() => uploads(calls)).toEqual([{ name: "lab_fixed.csv", kind: "lab", order: "auto" }]);
  await expect.poll(() => screen.queryByText("lab_results.csv"), { timeout: 5000 }).toBeNull();
});

test("the first type without an imported file is chosen", async () => {
  openApp("/columns/c2/import");
  await fileRow("lab_results.csv");
  expect(kindChoice(/^Laboratory results/).checked).toBe(true);
});

test("a file of another type is not uploaded as the chosen type without a question", async () => {
  const { calls } = openApp("/columns/c1/import");
  await fileRow("c201_lab.csv");
  const lab = new File(["sample_time,result_time,test,value,unit\n"], "march.csv");
  await userEvent.upload(picker(), lab);
  expect(await screen.findByText("march.csv looks like laboratory results, not historian data.")).toBeTruthy();
  expect(uploads(calls)).toEqual([]);

  await userEvent.click(screen.getByRole("button", { name: "Upload as laboratory results" }));
  await expect.poll(() => uploads(calls)).toEqual([{ name: "march.csv", kind: "lab", order: "auto" }]);
  expect(screen.queryByText(/looks like/)).toBeNull();

  await userEvent.upload(picker(), new File(["type,start,end\n"], "other.csv"));
  await userEvent.click(await screen.findByRole("button", { name: "Upload as historian data" }));
  await expect.poll(() => uploads(calls)[1]).toEqual({ name: "other.csv", kind: "historian", order: "auto" });
});

test("every type has an example file", async () => {
  openApp("/columns/c1/import");
  await fileRow("c201_lab.csv");
  await userEvent.click(kindChoice(/^Events/));
  const link = screen.getByRole<HTMLAnchorElement>("link", { name: "Download an example" });
  expect(link.download).toBe("example_events.csv");
  expect(decodeURIComponent(link.href)).toContain("grade_change,2026-05-03 08:00,2026-05-03 14:00,High purity,");
});

test("an upload that stops names the files that were not sent", async () => {
  const refuse = () => Response.json({ code: "wrong_type", message: "Upload a CSV, TXT, or Excel (.xlsx) file.", details: [] }, { status: 415 });
  const { calls } = openApp("/columns/c1/import", ({ method, body }) =>
    method === "POST" && body.includes("b.csv") ? refuse() : undefined,
  );
  await fileRow("c201_lab.csv");
  await userEvent.upload(picker(), ["a.csv", "b.csv", "c.csv"].map((name) => new File(["1"], name)));
  expect((await screen.findByRole("alert")).textContent).toContain("Not uploaded: b.csv, c.csv");
  expect(uploads(calls).map(({ name }) => name)).toEqual(["a.csv", "b.csv"]);
});

test("a file dropped during an upload does not start a second upload", async () => {
  const { calls } = openApp("/columns/c1/import");
  const answer = network.answer;
  let finishUpload = () => {};
  const uploaded = new Promise<void>((resolve) => (finishUpload = resolve));
  network.answer = async (request) => {
    if (request.method === "POST") await uploaded;
    return answer(request);
  };
  const target = await screen.findByText("Drop historian data here, or choose files");
  const drop = (name: string) => fireEvent.drop(target, { dataTransfer: { files: [new File(["a"], name)] } });
  drop("first.csv");
  await screen.findByText("Uploading…");
  drop("second.csv");
  finishUpload();
  expect(await screen.findByText("first.csv")).toBeTruthy();
  expect(await screen.findByText("Drop historian data here, or choose files")).toBeTruthy();
  expect(calls.filter(({ method }) => method === "POST")).toHaveLength(1);
});
