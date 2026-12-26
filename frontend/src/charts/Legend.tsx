import { type ReactNode, useId } from "react";
import styles from "./charts.module.css";

export type LegendKey =
  | "line" | "dot" | "sample" | "limit" | "investigate" | "watch" | "high" | "low" | "open" | "outside" | "range" | "window"
  | "offSpec" | "unused" | "flagged";

const shapes: Record<LegendKey, ReactNode> = {
  line: <path d="M1 7H19" stroke="var(--ink)" strokeWidth="2" />,
  dot: <circle cx="10" cy="7" r="3.5" fill="var(--ink)" />,
  sample: <circle cx="10" cy="7" r="4.5" fill="var(--ink)" />,
  limit: <path d="M1 7H19" stroke="var(--caution)" strokeWidth="1.5" strokeDasharray="5 3" />,
  investigate: <path d="M10 1l6 6-6 6-6-6z" fill="var(--investigate)" />,
  watch: <rect x="5" y="2" width="10" height="10" fill="var(--watch)" />,
  high: <path d="M10 2l5 5-5 5-5-5z" fill="var(--sheet)" stroke="var(--ink)" strokeWidth="1.5" />,
  low: <path d="M4 3h12l-6 9z" fill="var(--sheet)" stroke="var(--ink)" strokeWidth="1.5" />,
  open: <circle cx="10" cy="7" r="4" fill="var(--sheet)" stroke="var(--line-strong)" strokeWidth="1.5" />,
  outside: <path d="M10 1.5 16 12H4Z" fill="var(--caution)" />,
  range: <rect y="1" width="20" height="12" fill="var(--range)" />,
  window: <rect x=".75" y=".75" width="18.5" height="12.5" fill="none" stroke="var(--ink)" strokeWidth="1.5" />,
  offSpec: <rect y="1" width="20" height="12" fill="var(--caution-line)" />,
  unused: <Hatch color="var(--line-strong)" path="M0 7 7 0" />,
  flagged: <Hatch color="var(--caution-line)" path="M0 0 7 7" />,
};

export function Swatch({ kind }: { kind: LegendKey }) {
  return (
    <svg viewBox="0 0 20 14" width="20" height="14" aria-hidden="true">
      {shapes[kind]}
    </svg>
  );
}

function Hatch({ color, path }: { color: string; path: string }) {
  const id = useId();
  return (
    <>
      <pattern id={id} width="7" height="7" patternUnits="userSpaceOnUse">
        <path d={path} stroke={color} strokeWidth="1.2" />
      </pattern>
      <rect width="20" height="14" fill={`url(#${id})`} stroke={color} strokeWidth=".5" />
    </>
  );
}

export function Legend({ entries }: { entries: [LegendKey, string][] }) {
  return (
    <ul className={styles.legend}>
      {entries.map(([kind, text]) => (
        <li key={kind}>
          <Swatch kind={kind} />
          {text}
        </li>
      ))}
    </ul>
  );
}
