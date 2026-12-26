import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Problem } from "./Problem";
import styles from "./ui.module.css";

interface Props<T> {
  query: UseQueryResult<T, Error>;
  what: string;
  children: (content: T) => ReactNode;
}

/** Shows loading and error states for one query, then its content. */
export function Loaded<T>({ query, what, children }: Props<T>) {
  const problem = query.error && (
    <Problem title={`The app could not load ${what}.`} error={query.error} onRetry={() => void query.refetch()} />
  );
  if (query.data === undefined) {
    return problem ?? <p className={styles.loading} role="status">Loading {what}…</p>;
  }
  return (
    <>
      {problem}
      {children(query.data)}
    </>
  );
}
