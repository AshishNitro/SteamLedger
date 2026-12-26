import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { network } from "./network";

// jsdom has no canvas. The browser checks cover the charts.
vi.mock("../src/charts/SpecificSteamChart", () => ({ SpecificSteamChart: () => null }));
vi.mock("../src/charts/BalanceChart", () => ({ BalanceChart: () => null }));
vi.mock("../src/charts/TrendStack", () => ({ TrendStack: () => null }));

// The first test in a file also waits until its screen is loaded. On a busy computer that takes more than the default second.
configure({ asyncUtilTimeout: 4000 });

// jsdom has these elements without their behaviour.
Element.prototype.scrollIntoView = () => {};
window.scrollTo = () => {};
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
};

// Vitest cannot read a jsdom file, so an upload is sent as text with the name of the file and without its content.
const asText = (form: FormData) =>
  [...form]
    .map(([name, value]) => {
      const [fileName, content] = value instanceof File ? [`; filename="${value.name}"`, ""] : ["", value];
      return `Content-Disposition: form-data; name="${name}"${fileName}\r\n\r\n${content}\r\n`;
    })
    .join("");

// Node accepts only full addresses. A browser adds the origin.
const NodeRequest = globalThis.Request;
globalThis.Request = class extends NodeRequest {
  constructor(input: RequestInfo | URL, init?: RequestInit) {
    const address = typeof input === "string" ? new URL(input, window.location.origin) : input;
    super(address, init?.body instanceof FormData ? { ...init, body: asText(init.body) } : init);
  }
};

globalThis.fetch = (input, init) => network.answer(new Request(input, init));

afterEach(cleanup);
