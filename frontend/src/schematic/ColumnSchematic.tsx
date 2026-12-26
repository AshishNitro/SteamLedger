import { useId } from "react";
import type { Level } from "../api/types";
import styles from "./schematic.module.css";

export interface SchematicEntry {
  meaning: string;
  text: string;
  note?: string;
  mark: "set" | "missing" | "optional";
}

interface Props {
  label: string;
  entries: SchematicEntry[];
  /** Meaning to point out, for example the table row under the cursor. */
  highlight?: string | null;
  /** Draws the steam line in the colour of this level. */
  steamLevel?: Level;
}

interface Port {
  x: number;
  y: number;
  meanings: string[];
}

// The labels of a stream sit below its pipe.
const ports: Record<string, Port> = {
  overhead: { x: 6, y: 34, meanings: ["top_temperature", "column_pressure"] },
  drop: { x: 6, y: 124, meanings: ["column_dp"] },
  feed: { x: 6, y: 198, meanings: ["feed_flow", "feed_temperature", "feed_composition"] },
  base: { x: 6, y: 366, meanings: ["bottom_temperature"] },
  reflux: { x: 348, y: 62, meanings: ["reflux_flow", "reflux_ratio"] },
  distillate: { x: 348, y: 166, meanings: ["distillate_flow", "distillate_purity"] },
  steam: { x: 348, y: 272, meanings: ["specific_steam", "steam_flow", "steam_pressure", "steam_temperature", "duty_gj_h"] },
  condensate: { x: 348, y: 370, meanings: ["condensate_temperature"] },
  bottoms: { x: 348, y: 436, meanings: ["bottoms_flow"] },
};

const LINE = 19;

function PortMark({ kind }: { kind: SchematicEntry["mark"] }) {
  if (kind === "set") return <circle cx="5" cy="-4.5" r="4" className={styles.set} />;
  if (kind === "optional") return <circle cx="5" cy="-4.5" r="3.4" className={styles.optional} />;
  return <path d="M5-10 10.5-.5H-.5Z" className={styles.missing} />;
}

/** The column with its streams. Each entry sits beside the stream that it measures. */
export function ColumnSchematic({ label, entries, highlight = null, steamLevel }: Props) {
  const titleId = useId();
  const byMeaning = new Map(entries.map((entry) => [entry.meaning, entry]));
  const lit = (port: string) => (highlight !== null && ports[port]?.meanings.includes(highlight) ? "true" : undefined);

  return (
    <svg className={styles.schematic} viewBox="0 0 540 446" role="img" aria-labelledby={titleId}>
      <title id={titleId}>{label}</title>
      <g className={styles.pipes}>
        <path d="M8 176H206" data-lit={lit("feed")} />
        <path d="M232 44V20H302V38" data-lit={lit("overhead")} />
        <path d="M302 66V88" />
        <path d="M302 112V130H258" data-lit={lit("reflux")} />
        <path d="M302 130V144H532" data-lit={lit("distillate")} />
        <path d="M258 376H282V327" />
        <path d="M282 291V272H258" />
        <path d="M532 250H322V302H300" data-lit={lit("steam")} data-level={steamLevel} />
        <path d="M300 316H322V348H532" data-lit={lit("condensate")} />
        <path d="M232 396V414H532" data-lit={lit("bottoms")} />
      </g>
      <g className={styles.vessels}>
        <rect x="206" y="40" width="52" height="360" rx="26" data-lit={lit("base") ?? lit("drop")} />
        <circle cx="302" cy="52" r="14" />
        <rect x="276" y="88" width="52" height="24" rx="12" />
        <circle cx="282" cy="309" r="18" />
      </g>
      <path
        className={styles.trays}
        d="M206 84h38M220 108h38M206 132h38M220 156h38M206 196h38M220 220h38M206 244h38M220 268h38M206 292h38M220 316h38"
      />
      <path className={styles.trays} d="M293 56l6-8 6 8 6-8M271 312l7-8 7 8 7-8" />
      <g className={styles.heads}>
        <path d="m206 176-9-4.5v9zM258 130l9-4.5v9zM534 144l-9-4.5v9zM534 348l-9-4.5v9zM534 414l-9-4.5v9z" />
        <path d="m300 302 9-4.5v9z" data-level={steamLevel} />
      </g>
      {Object.entries(ports).map(([name, port]) => {
        const shown = port.meanings.flatMap((meaning) => byMeaning.get(meaning) ?? []);
        const lines = shown.flatMap((entry) => (entry.note ? [entry, entry.note] : [entry]));
        return (
          <g key={name} transform={`translate(${port.x} ${port.y})`}>
            {lines.map((line, index) =>
              typeof line === "string" ? (
                <text key={line} x="15" y={index * LINE} className={styles.note}>
                  {line}
                </text>
              ) : (
                <g key={line.meaning} transform={`translate(0 ${index * LINE})`} data-lit={line.meaning === highlight || undefined}>
                  <PortMark kind={line.mark} />
                  <text x="15">{line.text}</text>
                </g>
              ),
            )}
          </g>
        );
      })}
    </svg>
  );
}
