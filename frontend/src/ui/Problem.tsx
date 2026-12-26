import type { ReactNode } from "react";
import { ApiError } from "../api/client";
import { Mark } from "./Mark";
import styles from "./ui.module.css";

interface Props {
  title: string;
  error?: Error;
  onRetry?: () => void;
  retryLabel?: string;
  /** More buttons that help to solve the problem. */
  children?: ReactNode;
}

export function Problem({ title, error, onRetry, retryLabel = "Try again", children }: Props) {
  const details = error instanceof ApiError ? error.details : [];
  return (
    <div className={styles.problem} role="alert">
      <Mark kind="attention" />
      <div>
        <strong>{title}</strong>
        {error && <p>{error.message}</p>}
        {details.length > 0 && (
          <ul>
            {details.map((detail) => (
              <li key={detail}>{detail}</li>
            ))}
          </ul>
        )}
      </div>
      {(onRetry || children) && (
        <span className={styles.actions}>
          {onRetry && <button type="button" onClick={onRetry}>{retryLabel}</button>}
          {children}
        </span>
      )}
    </div>
  );
}
