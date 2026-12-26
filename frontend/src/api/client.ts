import createClient from "openapi-fetch";
import type { paths } from "./schema";
import type { ApiErrorBody } from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly details: string[] = [],
    options?: ErrorOptions,
  ) {
    super(message, options);
    this.name = "ApiError";
  }
}

export const api = createClient<paths>();

function isErrorBody(body: unknown): body is ApiErrorBody {
  return typeof body === "object" && body !== null && "message" in body && typeof body.message === "string";
}

function toApiError(status: number, body: unknown): ApiError {
  if (isErrorBody(body)) return new ApiError(status, body.message, body.details);
  if (status === 413) return new ApiError(status, "This file is larger than the upload limit.");
  if (status >= 502 && status <= 504) return new ApiError(status, "The server is not ready. Wait a moment, then try again.");
  return new ApiError(status, `The server returned an unexpected answer (status ${status}).`);
}

type Answer = { data?: unknown; error?: unknown; response: Response };
type Success<A extends Answer> = Extract<A, { error?: never }>;

function succeeded<A extends Answer>(answer: A): answer is Success<A> {
  return !("error" in answer);
}

/** Returns the body of a successful call. Every failure becomes an ApiError. */
export async function send<A extends Answer>(call: Promise<A>): Promise<Success<A>["data"]> {
  let answer: A;
  try {
    answer = await call;
  } catch (cause) {
    throw new ApiError(0, "The app cannot reach the server. Check the connection, then try again.", [], { cause });
  }
  if (!succeeded(answer)) throw toApiError(answer.response.status, answer.error);
  return answer.data;
}
