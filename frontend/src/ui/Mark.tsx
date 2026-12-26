import type { ReactNode } from "react";
import type { StepState } from "../lib/setup";
import styles from "./ui.module.css";

const shapes: Record<StepState["state"], ReactNode> = {
  todo: <circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.6 1.7" />,
  busy: <path d="M8 2.5a5.5 5.5 0 1 1-5.5 5.5" fill="none" stroke="currentColor" strokeWidth="2" />,
  attention: (
    <>
      <path d="M8 1.5 15 14H1Z" fill="currentColor" />
      <path d="M8 6v4M8 11.3v1.4" stroke="#fff" strokeWidth="1.6" />
    </>
  ),
  done: <path d="m3 8.5 3.4 3.4L13 4.6" fill="none" stroke="currentColor" strokeWidth="2" />,
  none: <circle cx="8" cy="8" r="2" fill="currentColor" />,
};

export function Mark({ kind }: { kind: StepState["state"] }) {
  return (
    <svg className={styles.mark} data-kind={kind} viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      {shapes[kind]}
    </svg>
  );
}
