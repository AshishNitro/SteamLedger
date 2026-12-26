import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { deferred } from "../src/charts/deferred";

const Chart = ({ unit }: { unit: string }) => <p>Chart in {unit}</p>;

test("a chart loads once, for all its places on the screen", async () => {
  let loads = 0;
  const Steam = deferred(async () => (loads++, Chart), 100);
  expect(loads).toBe(0);
  Steam.preload();
  render(
    <>
      <Steam unit="t/t" />
      <Steam unit="t/t feed" />
    </>,
  );
  expect(screen.getAllByText("Loading the chart…")).toHaveLength(2);
  expect(await screen.findByText("Chart in t/t")).toBeTruthy();
  expect(screen.getByText("Chart in t/t feed")).toBeTruthy();
  expect(loads).toBe(1);
});

test("a chart that does not load leaves the rest of the screen", async () => {
  const Steam = deferred<{ unit: string }>(() => Promise.reject(new Error("offline")), 100);
  render(
    <>
      <p>226 t</p>
      <Steam unit="t/t" />
    </>,
  );
  expect(await screen.findByText("The chart did not load. Reload the page to try again.")).toBeTruthy();
  expect(screen.getByText("226 t")).toBeTruthy();
});
