import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { useDeviation, useMeta, useTrends } from "../api/queries";
import type { Basis, DeviationDetail, Period } from "../api/types";
import { deferred } from "../charts/deferred";
import { Swatch } from "../charts/Legend";
import { basisUnits, conclusionNames, isOpen, levelNames, offSpecLabel, steamPer } from "../lib/deviations";
import { count, formatDuration, formatMeasure, formatMoney, formatNumber, formatShare, measureDigits } from "../lib/format";
import { formatPlantRange, formatPlantTime } from "../lib/plantTime";
import { inOrder, mainTrends } from "../lib/trend";
import { ColumnSchematic, type SchematicEntry } from "../schematic/ColumnSchematic";
import { Loaded } from "../ui/Loaded";
import { Mark } from "../ui/Mark";
import { ScreenTitle } from "../ui/ScreenTitle";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { ConclusionForm } from "./ConclusionForm";
import { Evidence } from "./Evidence";
import { Figure } from "./Figure";
import styles from "./results.module.css";
import { TimeList } from "./TimeList";

const TrendStack = deferred(async () => (await import("../charts/TrendStack")).TrendStack, 700);

const USUAL_PADDING = 72;

export function Investigation() {
  const { deviationId = "" } = useParams();
  const query = useDeviation(deviationId);
  // The trends are the largest answer. This request starts them beside the deviation instead of after it.
  useTrends(deviationId, USUAL_PADDING);
  return (
    <Loaded query={query} what="this deviation">
      {(deviation) => <Case key={deviation.id} deviation={deviation} />}
    </Loaded>
  );
}

function Case({ deviation }: { deviation: DeviationDetail }) {
  const zone = deviation.column.timezone;
  const increase = `Steam use ${formatNumber(deviation.excess_pct, 1)}% higher than comparable periods`;
  return (
    <>
      <p>
        <Link to="../deviations">Back to all deviations</Link>
      </p>
      <ScreenTitle
        title={deviation.kind === "off_spec_steam" ? offSpecLabel : increase}
        intro={`${formatPlantRange(deviation.start, deviation.end, zone)}, grade ${deviation.grade}. ${formatDuration(deviation.hours)} of it had stable operation.`}
        actions={
          <>
            {deviation.previous_id && (
              <Link className="button" to={`../deviations/${deviation.previous_id}`} aria-label="Previous deviation">
                Previous
              </Link>
            )}
            {deviation.next_id && (
              <Link className="button" to={`../deviations/${deviation.next_id}`} aria-label="Next deviation">
                Next
              </Link>
            )}
            <a className="button" href={`/api/deviations/${deviation.id}/report`} download>
              Download report
            </a>
          </>
        }
      />
      {deviation.run_id !== deviation.column.latest_run_id && (
        <p className={styles.notice} role="note">
          <Mark kind="attention" />
          <span>
            This result is from an older analysis. A conclusion that you save here does not appear in the newest one until you
            run the analysis again.
          </span>
          <Link to="../deviations">Go to the newest analysis</Link>
        </p>
      )}
      <CaseFigures deviation={deviation} />
      <div className={styles.pair}>
        <CaseReason deviation={deviation} />
        <Section title="What to check" intro="Suggestions for the next step. They are not a diagnosis.">
          <ul className={styles.limits}>
            {deviation.checks.map((check) => (
              <li key={check}>{check}</li>
            ))}
          </ul>
        </Section>
      </div>
      <CaseTrends deviation={deviation} />
      <div className={styles.pair}>
        <Section
          title="What else changed"
          intro="Measurements that differ from the comparable periods may be contributing. The app cannot show the cause."
        >
          <Evidence signals={deviation.signals} />
          <h3 className={styles.subhead}>Matched conditions</h3>
          <p className={styles.explain}>
            The app matched feed flow, feed composition, and pressure within the same grade. Purity is not matched. It shows
            if quality differs.
          </p>
          <Evidence signals={deviation.conditions} />
        </Section>
        <div className={styles.stack}>
          <Section title="On the column" intro="The average in this deviation against the median of the comparable periods.">
            <div className={ui.scroll}>
              <CaseSchematic deviation={deviation} />
            </div>
          </Section>
          <div id="conclusion">
            <Section title="Your conclusion" intro="The app shows the difference. An engineer decides what it means.">
              <ConclusionForm deviation={deviation} />
            </Section>
          </div>
        </div>
      </div>
      <div id="comparable">
        <Section
          title={`${deviation.comparables.length} comparable periods`}
          intro={`All of them are earlier than this deviation${deviation.basis === "feed" ? ", were on-spec," : ""} and have the same grade.`}
        >
          <PeriodTable periods={deviation.comparables} basis={deviation.basis} zone={zone} />
        </Section>
      </div>
      <CaseMethod deviation={deviation} />
    </>
  );
}

function CaseReason({ deviation }: { deviation: DeviationDetail }) {
  const { level, purity, purity_limit: limit, purity_sampled_at: sampledAt, off_spec_share: offSpecShare } = deviation;
  return (
    <Section title="Why this is listed">
      <div className={styles.reason}>
        <strong className={styles.level}>
          <Swatch kind={level} />
          {levelNames[level]}
        </strong>
        <p>{deviation.level_reason}</p>
      </div>
      <dl className={styles.facts}>
        <div>
          <dt>Comparison</dt>
          <dd>
            {count(deviation.period_count, "stable period")} here against{" "}
            <a href="#comparable">{count(deviation.comparable_count, "comparable earlier period")}</a> of the same grade.
          </dd>
        </div>
        <div>
          <dt>Product quality</dt>
          {purity === null ? (
            <dd>
              Quality is unknown. No laboratory result was valid for this time. The limit is {formatMeasure(limit, "wt%", 2)}.
            </dd>
          ) : (
            <dd>
              <strong>{formatMeasure(purity, "wt%", 2)}</strong>, {purity < limit ? "below" : "meets"} the limit of{" "}
              {formatMeasure(limit, "wt%", 2)}.{" "}
              {sampledAt && `Sample from ${formatPlantTime(sampledAt, deviation.column.timezone, "minute")}.`}
            </dd>
          )}
        </div>
        {offSpecShare > 0 && (
          <div>
            <dt>Off-spec product</dt>
            <dd>
              <strong>{formatShare(offSpecShare)}</strong> of the product was off-spec.{" "}
              {deviation.basis === "feed"
                ? "Steam is compared per tonne of feed."
                : "Steam is compared per tonne of on-spec product."}
            </dd>
          </div>
        )}
      </dl>
    </Section>
  );
}

function CaseFigures({ deviation }: { deviation: DeviationDetail }) {
  const unit = basisUnits[deviation.basis];
  const { estimated_value: value, currency, review } = deviation;
  return (
    <dl className={styles.figures}>
      <Figure
        name="Steam above expected"
        value={formatMeasure(deviation.excess_steam_t, "t")}
        note={`Between ${formatNumber(deviation.excess_steam_low_t)} and ${formatMeasure(deviation.excess_steam_high_t, "t")}`}
      />
      <Figure
        name="Specific steam"
        value={formatMeasure(deviation.specific_steam, unit)}
        note={`Expected ${formatNumber(deviation.expected_low)} to ${formatMeasure(deviation.expected_high, unit)}`}
      />
      {value !== null && currency ? (
        <Figure
          name="Estimated value"
          value={formatMoney(value, currency)}
          note="Possible steam loss at the site's steam cost"
        />
      ) : (
        <Figure name="Estimated value" value="No steam cost" note="Add it in the column settings" />
      )}
      <Figure
        name="Conclusion"
        value={review ? conclusionNames[review.conclusion] : isOpen(deviation) ? "To review" : "Not needed"}
        note={
          review ? (
            `${review.reviewed_by}, ${formatPlantTime(review.reviewed_at, deviation.column.timezone, "day")}`
          ) : (
            <a href="#conclusion">Write a conclusion</a>
          )
        }
      />
    </dl>
  );
}

const paddings = [
  { hours: 0, label: "Only this deviation" },
  { hours: 24, label: "1 day before and after" },
  { hours: USUAL_PADDING, label: "3 days before and after" },
  { hours: 168, label: "7 days before and after" },
  { hours: 336, label: "14 days before and after" },
];

function CaseTrends({ deviation }: { deviation: DeviationDetail }) {
  const [padHours, setPadHours] = useState(USUAL_PADDING);
  const [showAll, setShowAll] = useState(false);
  const trends = useTrends(deviation.id, padHours);
  const meta = useMeta();
  useEffect(TrendStack.preload, []);

  const eventNames = useMemo(() => new Map(meta.data?.event_types.map((type) => [type.id, type.label])), [meta.data]);
  const { conditions, signals } = deviation;
  const all = useMemo(() => inOrder(trends.data?.series ?? []), [trends.data]);
  const main = useMemo(() => mainTrends(all, [...conditions, ...signals]), [all, conditions, signals]);

  return (
    <Section
      title="Trends"
      intro="The first trend compares steam with its expected range. Below it: product quality, feed, and the measurements that changed."
      actions={
        <div className={styles.trendControls}>
          <label>
            Time shown
            <select value={padHours} onChange={(event) => setPadHours(Number(event.target.value))}>
              {paddings.map(({ hours, label }) => (
                <option key={hours} value={hours}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {main.length < all.length && (
            <label>
              <input type="checkbox" checked={showAll} onChange={(event) => setShowAll(event.target.checked)} />
              Show all {all.length} measurements
            </label>
          )}
        </div>
      }
    >
      <Loaded query={trends} what="the trends">
        {(loaded) => (
          <>
            <div className={styles.refreshing} data-old={trends.isPlaceholderData}>
              <TrendStack trends={loaded} series={showAll ? all : main} deviation={deviation} eventNames={eventNames} />
            </div>
            <h3 className={styles.subhead}>Not used in the time shown</h3>
            {loaded.exclusions.length === 0 ? (
              <p className={ui.empty}>The analysis used all of this time.</p>
            ) : (
              <TimeList times={loaded.exclusions} zone={loaded.timezone} />
            )}
          </>
        )}
      </Loaded>
    </Section>
  );
}

function CaseSchematic({ deviation }: { deviation: DeviationDetail }) {
  const compared = [...deviation.conditions, ...deviation.signals].map((signal): SchematicEntry => {
    const digits = measureDigits(signal.meaning);
    return {
      meaning: signal.meaning,
      text: signal.label,
      note: `${formatNumber(signal.actual, digits)} against ${formatMeasure(signal.comparable_median, signal.unit, digits)}`,
      mark: "set",
    };
  });
  const steam: SchematicEntry = {
    meaning: "specific_steam",
    text: "Specific steam",
    note: `${formatNumber(deviation.specific_steam)} against ${formatMeasure(deviation.expected, basisUnits[deviation.basis])}`,
    mark: "set",
  };
  return (
    <ColumnSchematic
      label="Distillation column with this deviation and its comparable periods"
      entries={[steam, ...compared]}
      steamLevel={deviation.level}
    />
  );
}

const FIRST_PERIODS = 8;

function PeriodTable({ periods, basis, zone }: { periods: Period[]; basis: Basis; zone: string }) {
  const [all, setAll] = useState(false);
  const newestFirst = periods.toSorted((a, b) => Date.parse(b.start) - Date.parse(a.start));
  const shown = all ? newestFirst : newestFirst.slice(0, FIRST_PERIODS);
  return (
    <>
      <div className={ui.scroll}>
        <table>
          <thead>
            <tr>
              <th>Start</th>
              <th data-number>Specific steam, {basisUnits[basis]}</th>
              <th data-number>Steam, t/h</th>
              <th data-number>Feed, t/h</th>
              <th data-number>Pressure, bar</th>
              <th data-number>Feed composition, wt%</th>
              <th data-number>Purity, wt%</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((period) => (
              <tr key={period.id}>
                <td data-time>{formatPlantTime(period.start, zone, "minute")}</td>
                <td data-number>{formatNumber(steamPer(period, basis))}</td>
                <td data-number>{formatNumber(period.steam_flow)}</td>
                <td data-number>{formatNumber(period.feed_flow)}</td>
                <td data-number>{formatNumber(period.column_pressure, 3)}</td>
                <td data-number>{formatNumber(period.feed_composition)}</td>
                <td data-number>{formatNumber(period.purity, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!all && periods.length > FIRST_PERIODS && (
        <button className={styles.showAll} onClick={() => setAll(true)}>
          Show all {periods.length}
        </button>
      )}
    </>
  );
}

function CaseMethod({ deviation: { run, column } }: { deviation: DeviationDetail }) {
  return (
    <Section title="Data and method">
      <p>
        Analysis from {formatPlantTime(run.created_at, column.timezone, "minute")} by {run.created_by}. Engine{" "}
        {run.engine_version}, tag mapping version {run.mapping_version},{" "}
        <Link to="../method">rules version {run.rules_version}</Link>
        {run.rules_approved ? "." : ", not approved by an engineer."}
      </p>
      {run.summary && (
        <ul className={styles.limits}>
          {run.summary.limits.map((limit) => (
            <li key={limit}>{limit}</li>
          ))}
        </ul>
      )}
      <details>
        <summary>Files in this analysis</summary>
        <ul className={styles.hashes}>
          {run.files.map((file) => (
            <li key={file.id}>
              {file.name} {file.deleted && "(deleted later) "}
              <code>{file.sha256}</code>
            </li>
          ))}
        </ul>
      </details>
    </Section>
  );
}
