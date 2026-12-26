import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";
import { ApiError } from "./client";
import { keys } from "./queries";

const isRefusal = (error: Error) => error instanceof ApiError && error.status >= 400 && error.status < 500;

export function createQueryClient(): QueryClient {
  const endSessionOn401 = (error: Error) => {
    if (error instanceof ApiError && error.status === 401) client.setQueryData(keys.me, null);
  };
  const client = new QueryClient({
    queryCache: new QueryCache({ onError: endSessionOn401 }),
    mutationCache: new MutationCache({ onError: endSessionOn401 }),
    // The server can be on the plant network, so requests must also run when the browser reports no internet.
    defaultOptions: {
      queries: { networkMode: "always", retry: (failures, error) => failures < 1 && !isRefusal(error), retryDelay: 500 },
      mutations: { networkMode: "always" },
    },
  });
  return client;
}
