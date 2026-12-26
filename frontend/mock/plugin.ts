import type { IncomingMessage, ServerResponse } from "node:http";
import type { Connect, Plugin } from "vite";
import { MockServer } from "./server.ts";

async function readBody(request: IncomingMessage): Promise<Buffer> {
  const chunks: Buffer[] = [];
  for await (const chunk of request) chunks.push(chunk);
  return Buffer.concat(chunks);
}

/** Answers /api from memory during `npm run dev:mock`. The production build never imports this file. */
export function mockApi(): Plugin {
  const server = new MockServer();

  async function answer(request: Connect.IncomingMessage, response: ServerResponse) {
    const body = await readBody(request);
    await new Promise((resolve) => setTimeout(resolve, 150));
    const url = new URL(request.originalUrl ?? "/", "http://mock");
    const { status, json } = server.respond(request.method ?? "GET", url, body);
    response.writeHead(status, { "Content-Type": "application/json" }).end(json);
  }

  return {
    name: "columnwise-mock-api",
    apply: "serve",
    configureServer: ({ middlewares }) => {
      middlewares.use("/api", (request, response, next) => {
        answer(request, response).catch(next);
      });
    },
  };
}
