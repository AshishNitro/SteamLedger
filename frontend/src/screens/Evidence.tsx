import type { Signal } from "../api/types";
import { formatMeasure, formatNumber, measureDigits } from "../lib/format";
import styles from "./results.module.css";

const directions: Record<Signal["direction"], { name: string; arrow: string }> = {
  higher: { name: "Higher", arrow: "M6 1 11 8H1Z" },
  lower: { name: "Lower", arrow: "M6 11 11 4H1Z" },
  similar: { name: "Similar", arrow: "M1 4h10v1.6H1zM1 7.4h10V9H1z" },
};

/** Each measurement with its average here, and the range of the comparable periods. */
export function Evidence({ signals }: { signals: Signal[] }) {
  if (signals.length === 0) return <p>No optional measurements are mapped, so the app has no evidence to show.</p>;
  return (
    <ul className={styles.evidence}>
      {signals.map((signal) => (
        <li key={signal.meaning} data-direction={signal.direction}>
          <span className={styles.direction}>
            <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true">
              <path d={directions[signal.direction].arrow} fill="currentColor" />
            </svg>
            {directions[signal.direction].name}
          </span>
          <div>
            <strong>{signal.label}</strong>
            {signal.direction !== "similar" && <p>{signal.text}</p>}
          </div>
          <RangePlot signal={signal} />
        </li>
      ))}
    </ul>
  );
}

const WIDTH = 170;

function RangePlot({ signal }: { signal: Signal }) {
  const { actual, comparable_low: low, comparable_high: high, comparable_median: median, unit } = signal;
  const digits = measureDigits(signal.meaning);
  const from = Math.min(actual, low);
  const span = Math.max(actual, high) - from || 1;
  const x = (value: number) => 8 + ((value - from) / span) * (WIDTH - 16);
  return (
    <figure className={styles.rangePlot}>
      <svg viewBox={`0 0 ${WIDTH} 20`} width={WIDTH} height="20" aria-hidden="true">
        <path d={`M4 10H${WIDTH - 4}`} stroke="var(--line)" />
        <rect x={x(low)} y="4" width={Math.max(x(high) - x(low), 2)} height="12" fill="var(--range)" />
        <path d={`M${x(median)} 4V16`} stroke="var(--sheet)" strokeWidth="2" />
        <circle cx={x(actual)} cy="10" r="5" fill="var(--ink)" stroke="var(--sheet)" strokeWidth="1.5" />
      </svg>
      <figcaption>
        <b>{formatMeasure(actual, unit, digits)}</b> here, {formatNumber(low, digits)} to {formatMeasure(high, unit, digits)} comparable
      </figcaption>
    </figure>
  );
}
