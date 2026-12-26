import { Link } from "react-router";
import { useQuality, useRuns } from "../api/queries";
import type { Column, Quality as QualityResult, RunSummary, TagHealth, TimeShare } from "../api/types";
import { deferred } from "../charts/deferred";
import { count, formatDuration, formatShare, unitName } from "../lib/format";
import { flaggedTimes, timeToWinBack } from "../lib/quality";
import { Loaded } from "../ui/Loaded";
import { ScreenTitle } from "../ui/ScreenTitle";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { useColumnContext } from "./ColumnLayout";
import { RunBar } from "./RunBar";
import styles from "./results.module.css";
import { TimeList } from "./TimeList";

const BalanceChart = deferred(async () => (await import("../charts/BalanceChart")).BalanceChart, 320);

export function Quality() {
  const column = useColumnContext();
  const runs = useRuns(column.id);
  return (
    <>
      <ScreenTitle
        title="Data quality"
        intro="How much of the data the app can use. It flags gaps, stuck sensors, and impossible values. It never fills them."
      />
      <RunBar column={column} kind="quality" />
      <Loaded query={runs} what="the data checks">
        {(list) => {
          const checked = list.find((run) => run.status === "done");
          return checked ? <Checked column={column} runId={checked.id} /> : <NotChecked column={column} />;
        }}
      </Loaded>
    </>
  );
}

function NotChecked({ column }: { column: Column }) {
  return (
    <Section title="No data checks yet">
      <div className={ui.empty}>
        <p>
          The data checks show gaps, stuck sensors, and the material balance. You can run them before every tag is mapped.
        </p>
        {!column.setup.can_check_quality && <Link to="../tags">Go to tags</Link>}
      </div>
    </Section>
  );
}

function Checked({ column, runId }: { column: Column; runId: string }) {
  const quality = useQuality(runId);
  return (
    <Loaded query={quality} what="the data checks">
      {(result) => (
        <>
          {result.run.summary && (
            <>
              <TimeSplit summary={result.run.summary} />
              <ToCorrect shares={result.run.summary.time_shares} />
            </>
          )}
          <Sensors tags={result.tags} />
          <div id="balance">
            <Balance result={result} column={column} />
          </div>
          <div id="flagged">
            <Section
              title="Flagged data"
              intro="The original readings stay in the app. The analysis does not use the flagged ones. The longest time is first."
            >
              {result.issues.length === 0 ? (
                <p className={ui.empty}>The checks found no problems.</p>
              ) : (
                <TimeList times={flaggedTimes(result.issues, result.tags)} zone={column.timezone} />
              )}
            </Section>
          </div>
          <Section title="Excluded time" intro="The app does not compare steam use inside these times.">
            {result.exclusions.length === 0 ? (
              <p className={ui.empty}>Nothing was excluded.</p>
            ) : (
              <TimeList times={result.exclusions} zone={column.timezone} />
            )}
          </Section>
        </>
      )}
    </Loaded>
  );
}

function TimeSplit({ summary }: { summary: RunSummary }) {
  const total = summary.time_shares.reduce((sum, share) => sum + share.hours, 0);
  const longest = Math.max(...summary.time_shares.map((share) => share.hours));
  return (
    <Section
      title={`${formatShare(summary.usable_share)} of operating time supports a result`}
      intro={`The column operated for ${formatDuration(summary.operating_hours)} in this data.`}
    >
      <table className={styles.shares}>
        <thead className="visually-hidden">
          <tr>
            <th>Time</th>
            <th>Length</th>
            <th>Share of all time</th>
          </tr>
        </thead>
        <tbody>
          {summary.time_shares.map((share) => (
            <tr key={share.id}>
              <td>{share.label}</td>
              <td>
                <span className={styles.bar} data-usable={share.usable} style={{ width: `${(share.hours / longest) * 100}%` }} />
              </td>
              <td data-number>{formatDuration(share.hours)}</td>
              <td data-number>{formatShare(share.hours / total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className={ui.note}>Solid bars support a result. Hatched bars do not.</p>
    </Section>
  );
}

function ToCorrect({ shares }: { shares: TimeShare[] }) {
  const problems = timeToWinBack(shares);
  return (
    <Section title="What to correct first" intro="Data problems come first, the one that costs the most time at the top. Run the checks again after a correction.">
      {problems.length === 0 ? (
        <p className={ui.empty}>
          Nothing. No data problem reduces the time with a result. The rest is normal operation, such as shutdowns and
          changes of the feed.
        </p>
      ) : (
        <ol className={styles.problems}>
          {problems.map(({ id, label, hours, text, link }) => (
            <li key={id}>
              <strong>{label}</strong> <span>{formatDuration(hours)} without a result</span>
              <p>
                {text} {link && <GoTo {...link} />}
              </p>
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}

function GoTo({ to, text }: { to: string; text: string }) {
  return to.startsWith("#") ? <a href={to}>{text}</a> : <Link to={to}>{text}</Link>;
}

function Sensors({ tags }: { tags: TagHealth[] }) {
  const worstFirst = tags.toSorted((a, b) => a.good_share - b.good_share);
  return (
    <Section title="Sensors" intro="The sensor with the fewest good readings is first.">
      <table className={ui.cards}>
        <thead>
          <tr>
            <th>Meaning</th>
            <th>Tag</th>
            <th data-number>Good readings</th>
            <th data-number>Gaps</th>
            <th data-number>Stuck</th>
            <th data-number>Impossible values</th>
          </tr>
        </thead>
        <tbody>
          {worstFirst.map((tag) => (
            <tr key={tag.tag}>
              <td>
                {tag.label}, {unitName(tag.unit)}
              </td>
              <td data-label="Tag">{tag.tag}</td>
              <td data-number data-label="Good readings">{formatShare(tag.good_share, 1)}</td>
              <td data-number data-label="Gaps">{tag.gap_hours === 0 ? "None" : formatDuration(tag.gap_hours)}</td>
              <td data-number data-label="Stuck">{tag.stuck_hours === 0 ? "None" : formatDuration(tag.stuck_hours)}</td>
              <td data-number data-label="Impossible values">{tag.impossible_count === 0 ? "None" : tag.impossible_count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

function Balance({ result, column }: { result: QualityResult; column: Column }) {
  const outside = result.balance.filter((point) => !point.ok).length;
  const { summary } = result.run;
  return (
    <Section
      title="Material balance"
      intro={`Feed minus distillate and bottoms, as a share of feed. The limit is ${result.balance_limit_pct}%.`}
    >
      {result.balance.length === 0 || !summary ? (
        <p className={ui.empty}>
          The balance needs a tag for feed, distillate, and bottoms flow, and at least one stable period.
        </p>
      ) : (
        <>
          <p>
            {outside === 0
              ? `All ${result.balance.length} stable periods are inside the limit.`
              : `${count(outside, "period")} of ${result.balance.length} outside the limit. Check the three flow meters for these times.`}
          </p>
          <BalanceChart
            points={result.balance}
            limitPct={result.balance_limit_pct}
            start={summary.data_start}
            end={summary.data_end}
            zone={column.timezone}
          />
        </>
      )}
    </Section>
  );
}
