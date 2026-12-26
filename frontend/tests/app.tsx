import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { MockServer } from "../mock/server.ts";
import { createQueryClient } from "../src/api/queryClient";
import { routes } from "../src/routes";
import { network } from "./network";

interface Call {
  method: string;
  path: string;
  body: string;
}

type Override = (call: Call) => Response | undefined;

/** Opens the real app at one address against the mock API. An override replaces single answers. */
export function openApp(address: string, override: Override = () => undefined) {
  const server = new MockServer();
  server.loggedIn = true;
  const calls: Call[] = [];

  network.answer = async (request) => {
    const url = new URL(request.url);
    const body = await request.text();
    const call = { method: request.method, path: url.pathname, body };
    calls.push(call);
    const replaced = override(call);
    if (replaced) return replaced;
    const { status, json } = server.respond(request.method, url, Buffer.from(body));
    return new Response(json, { status, headers: { "Content-Type": "application/json" } });
  };

  const router = createMemoryRouter(routes, { initialEntries: [address] });
  render(
    <QueryClientProvider client={createQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { calls, server, router };
}
