import { useEffect, useMemo } from "react";
import { Link, useNavigate } from "react-router";
import { useDeviations, useMeta, usePeriods, useRules, useRuns } from "../api/queries";
import type { Column, Deviation, Run, RunSummary, RuleSet } from "../api/types";
import { deferred } from "../charts/deferred";
import { Swatch } from "../charts/Legend";
import { basisUnits, byLevel, changedSignals, conclusionNames, isOpen, levelRule, offSpecLabel } from "../lib/deviations";
import { count, formatDuration, formatMeasure, formatMoney, formatNumber, formatShare } from "../lib/format";
import { formatPlantTime } from "../lib/plantTime";
import { timeToWinBack } from "../lib/quality";
import { Loaded } from "../ui/Loaded";
import { Mark } from "../ui/Mark";
import { ScreenTitle } from "../ui/ScreenTitle";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { useColumnContext } from "./ColumnLayout";
import { Figure } from "./Figure";
import { RunBar } from "./RunBar";
import styles from "./results.module.css";

const SpecificSteamChart = deferred(
  async () => (await import("../charts/SpecificSteamChart")).SpecificSteamChart,
  440,
);

export function Deviations() {
  const column = useColumnContext();
  const runs = useRuns(column.id);
  return (
    <>
      <ScreenTitle
        title="Deviations"
        intro="Times when the column used more steam per tonne of product than in comparable earlier periods."
      />
      <RunBar column={column} kind="full" />
      <Loaded query={runs} what="the analysis">
        {(list) => {
          const run = list.find(({ kind, status }) => kind === "full" && status === "done");
          return run?.summary ? <Result column={column} run={run} summary={run.summary} /> : <NoResult column={column} />;
        }}
      </Loaded>
    </>
  );
}

function NoResult({ column: { setup } }: { column: Column }) {
  const meta = useMeta();
  const missing = meta.data?.meanings.filter((meaning) => setup.missing_required.includes(meaning.id)) ?? [];
  return (
    <Section title="No analysis yet">
      <div className={ui.empty}>
        {missing.length === 0 || setup.files_pending > 0 ? (
          <p>
            The analysis finds stable periods, compares each one with similar earlier periods, and lists the times with higher
            steam use. Check the <Link to="../events">events</Link> first: a missing shutdown can look like a deviation.
          </p>
        ) : (
          <>
            <p>The analysis cannot start. These measurements still need a tag:</p>
            <ul>
              {missing.map((meaning) => (
                <li key={meaning.id}>{meaning.label}</li>
              ))}
            </ul>
          </>
        )}
      </div>
    </Section>
  );
}

function Result({ column, run, summary }: { column: Column; run: Run; summary: RunSummary }) {
  const deviations = useDeviations(run.id);
  // Starts beside the deviations, because the chart also needs a moment to draw.
  const periods = usePeriods(run.id);
  const rules = useRules(column.id);
  const comparedHours = summary.time_shares.reduce((sum, share) => sum + (share.usable ? share.hours : 0), 0);
  if (comparedHours === 0) return <NothingCompared summary={summary} />;
  return (
    <Loaded query={deviations} what="the deviations">
      {(list) => (
        <>
          <Figures summary={summary} deviations={list} comparedHours={comparedHours} />
          <DeviationLists
            deviations={list}
            usableShare={summary.usable_share}
            rules={rules.data?.history.find(({ version }) => version === run.rules_version)}
            zone={column.timezone}
          />
          <SteamHistory column={column} periods={periods} summary={summary} deviations={list} />
          <Limits summary={summary} />
        </>
      )}
    </Loaded>
  );
}

/** An empty list would look like normal steam use, so this result has its own screen. */
function NothingCompared({ summary }: { summary: RunSummary }) {
  const reasons = timeToWinBack(summary.time_shares);
  return (
    <>
      <Section title="No result: the app could not compare any time">
        <div className={ui.empty}>
          <p>This does not mean that steam use is normal. The data did not give a period with enough comparable earlier periods.</p>
          {reasons.length > 0 && (
            <ul className={styles.limits}>
              {reasons.map(({ id, label, hours, text }) => (
                <li key={id}>
                  <strong>{label}</strong>, {formatDuration(hours)}. {text}
                </li>
              ))}
            </ul>
          )}
          <Link to="../quality">See the data quality</Link>
        </div>
      </Section>
      <Limits summary={summary} />
    </>
  );
}

function Limits({ summary }: { summary: RunSummary }) {
  const { range_coverage: coverage, baseline_error_pct: error, limits } = summary;
  return (
    <Section title="How far you can trust this result">
      <ul className={styles.limits}>
        {limits.map((limit) => (
          <li key={limit}>{limit}</li>
        ))}
        {coverage !== null && (
          <li>
            {formatShare(coverage)} of the periods outside the deviations were inside the expected range.
            {error !== null && ` Their median difference from the expected steam was ${formatNumber(error, 1)}%.`}
          </li>
        )}
      </ul>
    </Section>
  );
}

interface HistoryProps {
  column: Column;
  periods: ReturnType<typeof usePeriods>;
  summary: RunSummary;
  deviations: Deviation[];
}

function SteamHistory({ column, periods, summary, deviations }: HistoryProps) {
  const navigate = useNavigate();
  useEffect(SpecificSteamChart.preload, []);
  const levels = useMemo(() => new Map(deviations.map((deviation) => [deviation.id, deviation.level])), [deviations]);
  return (
    <Loaded query={periods} what="the periods">
      {(list) => {
        const shared = {
          periods: list.periods,
          levels,
          start: summary.data_start,
          end: summary.data_end,
          zone: column.timezone,
          onOpen: (id: string) => void navigate(id),
        };
        return (
          <>
            <Section
              title="Specific steam over time"
              intro="Tonnes of steam per tonne of on-spec product. Each mark is one stable period. Select a marked deviation to open it."
            >
              <SpecificSteamChart basis="product" {...shared} />
            </Section>
            {list.periods.some((period) => period.basis === "feed") && (
              <Section
                title="Steam while the product was off-spec"
                intro="Tonnes of steam per tonne of feed. This has its own scale. Do not compare it with the chart above."
              >
                <SpecificSteamChart basis="feed" {...shared} />
              </Section>
            )}
          </>
        );
      }}
    </Loaded>
  );
}

interface ListProps {
  deviations: Deviation[];
  usableShare: number;
  rules: RuleSet | undefined;
  zone: string;
}

function DeviationLists({ deviations, usableShare, rules, zone }: ListProps) {
  const { investigate, watch } = byLevel(deviations);
  const [first] = investigate;
  const order = investigate.length > 1 ? " Items without a conclusion come first, then the most steam above expected." : "";
  return (
    <>
      <Section
        title={`${investigate.length} to investigate`}
        intro={levelRule("investigate", rules) + order}
        actions={
          first && isOpen(first) && (
            <Link className={`button ${styles.nextStep}`} to={first.id}>
              Open the first item
            </Link>
          )
        }
      >
        {investigate.length === 0 ? (
          <p className={ui.empty}>
            Nothing reached the investigate level in {formatShare(usableShare)} of the operating time. The app gives no
            result for the rest.
          </p>
        ) : (
          <DeviationTable deviations={investigate} zone={zone} />
        )}
      </Section>
      {watch.length > 0 && (
        <details className={styles.watch}>
          <summary>
            <Swatch kind="watch" />
            <strong>{count(watch.length, "watch item")}</strong>
            <span>{levelRule("watch", rules)} You do not need to give a conclusion.</span>
          </summary>
          <DeviationTable deviations={watch} zone={zone} />
        </details>
      )}
    </>
  );
}

interface FiguresProps {
  summary: RunSummary;
  deviations: Deviation[];
  comparedHours: number;
}

function Figures({ summary, deviations, comparedHours }: FiguresProps) {
  const { investigate } = byLevel(deviations);
  const sum = (value: (deviation: Deviation) => number) => investigate.reduce((total, item) => total + value(item), 0);
  const highHours = sum(({ hours }) => hours);
  const between = `${formatNumber(sum((item) => item.excess_steam_low_t), 0)} to ${formatMeasure(sum((item) => item.excess_steam_high_t), "t", 0)}`;
  const value =
    summary.estimated_value !== null && summary.currency
      ? `Possible steam loss, estimated value ${formatMoney(summary.estimated_value, summary.currency)}`
      : "Add a steam cost in the column settings to see an estimated value";
  return (
    <dl className={styles.figures}>
      <Figure
        name="Steam above expected"
        value={formatMeasure(summary.excess_steam_t, "t", 0)}
        note={investigate.length > 0 ? `${between}. ${value}` : "Nothing to investigate"}
      />
      <Figure
        name="Time with high steam use"
        value={highHours === 0 ? "None" : formatDuration(highHours)}
        note={`In the items to investigate. ${formatDuration(comparedHours)} have a result, ${formatShare(summary.usable_share)} of the operating time`}
      />
      <Figure name="To review" value={deviations.filter(isOpen).length} note={`of ${investigate.length} to investigate`} />
      <Figure name="Watch items" value={summary.watch_items} note="Smaller increases" />
      <Figure name="Off-spec warnings" value={summary.off_spec_warnings} note={offSpecLabel} />
    </dl>
  );
}

function DeviationTable({ deviations, zone }: { deviations: Deviation[]; zone: string }) {
  return (
    <>
      <table className={`${ui.cards} ${styles.deviations}`}>
        <thead>
          <tr>
            <th>Time</th>
            <th data-number>Steam above expected</th>
            <th data-number>Specific steam</th>
            <th>May be contributing</th>
            <th>Conclusion</th>
          </tr>
        </thead>
        <tbody>
          {deviations.map((deviation) => (
            <tr key={deviation.id}>
              <td>
                <Link to={deviation.id}>{formatPlantTime(deviation.start, zone, "minute")}</Link>
                <small>
                  {formatDuration(deviation.hours)}, grade {deviation.grade}
                </small>
                {deviation.kind === "off_spec_steam" && <span className={styles.offSpec}>{offSpecLabel}</span>}
              </td>
              <td data-number data-label="Steam above expected">
                <strong>{formatMeasure(deviation.excess_steam_t, "t")}</strong>
                <small>
                  {formatNumber(deviation.excess_steam_low_t)} to {formatMeasure(deviation.excess_steam_high_t, "t")}
                </small>
              </td>
              <td data-number data-label="Specific steam">
                {formatMeasure(deviation.specific_steam, basisUnits[deviation.basis])}
                <small>{formatMeasure(deviation.excess_pct, "%", 1)} above expected</small>
              </td>
              <td data-label="May be contributing">
                <Changed deviation={deviation} />
              </td>
              <td data-label="Conclusion">
                <ConclusionState deviation={deviation} zone={zone} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {deviations.some(({ kind }) => kind === "off_spec_steam") && (
        <p className={ui.note}>
          “{offSpecLabel}”: the laboratory result was below the purity limit, so the app compares steam per tonne of feed.
        </p>
      )}
    </>
  );
}

/** The strongest signal in full. The others only by name, so that no change stays hidden. */
function Changed({ deviation }: { deviation: Deviation }) {
  const [strongest, ...others] = changedSignals(deviation);
  if (!strongest) return "No other measurement changed clearly.";
  return (
    <>
      {strongest.text}
      {others.length > 0 && <small>Also different: {others.map(({ label }) => label.toLowerCase()).join(", ")}</small>}
    </>
  );
}

function ConclusionState({ deviation, zone }: { deviation: Deviation; zone: string }) {
  const { review } = deviation;
  if (!review) {
    return (
      <span className={styles.conclusion}>
        <Mark kind={isOpen(deviation) ? "todo" : "none"} />
        {isOpen(deviation) ? "To review" : "Not needed"}
      </span>
    );
  }
  return (
    <>
      <span className={styles.conclusion}>
        <Mark kind="done" />
        {conclusionNames[review.conclusion]}
      </span>
      <small>
        {formatPlantTime(review.reviewed_at, zone, "day")}
        {review.carried_over && ", from an earlier run"}
      </small>
    </>
  );
}
