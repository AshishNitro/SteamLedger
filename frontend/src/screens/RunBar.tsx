import { type ReactNode, useState } from "react";
import { Link } from "react-router";
import { isActive, useRules, useRuns, useStartRun } from "../api/queries";
import type { Column, Run, RunKind, Setup } from "../api/types";
import { count } from "../lib/format";
import { formatPlantTime } from "../lib/plantTime";
import { changesAfter, runTime } from "../lib/runs";
import { Mark } from "../ui/Mark";
import { Problem } from "../ui/Problem";
import styles from "./results.module.css";

const texts: Record<RunKind, { button: string; wait: string; queued: string; running: string; finished: string }> = {
  full: {
    button: "Run analysis",
    wait: "Wait until every file is imported or deleted. Then run the analysis.",
    queued: "The analysis is waiting to start.",
    running: "The analysis is running.",
    finished: "The analysis is finished.",
  },
  quality: {
    button: "Run data checks",
    wait: "Wait until every file is imported or deleted. Then run the data checks.",
    queued: "The data checks are waiting to start.",
    running: "The data checks are running.",
    finished: "The data checks are finished.",
  },
};

/** Why the button does not work now. */
function obstacle(setup: Setup, kind: RunKind): ReactNode {
  if (setup.files_pending > 0) return texts[kind].wait;
  if (kind === "full" && !setup.can_analyze) {
    return (
      <>
        {count(setup.missing_required.length, "required measurement")} without a tag. <Link to="../tags">Go to tags</Link>
      </>
    );
  }
  return kind === "quality" && !setup.can_check_quality && "The checks need at least one tag with a meaning and a unit.";
}

/** Starts a run, shows its progress and its last failure, and says which data the result on the screen comes from. */
export function RunBar({ column, kind }: { column: Column; kind: RunKind }) {
  const runs = useRuns(column.id);
  const rules = useRules(column.id);
  const start = useStartRun(column.id);
  const [watchedId, setWatchedId] = useState<string | null>(null);

  const active = runs.data?.find(isActive);
  if (active && active.id !== watchedId) setWatchedId(active.id);
  // A full analysis includes the data checks.
  const finished = runs.data?.filter((run) => !isActive(run) && (run.kind === kind || run.kind === "full")) ?? [];
  const [newest] = finished;
  const shown = finished.find((run) => run.status === "done");
  const changes = shown ? changesAfter(shown, column.setup, rules.data?.current) : [];
  const blocked = obstacle(column.setup, kind);
  const isNextStep = !shown || changes.length > 0 || newest?.status === "failed";

  return (
    <div className={styles.runBar}>
      <button
        data-kind={isNextStep ? "primary" : undefined}
        disabled={Boolean(blocked) || active !== undefined || start.isPending}
        onClick={() => start.mutate(kind)}
      >
        {texts[kind].button}
        {shown && " again"}
      </button>
      <div className={styles.runState}>
        <div role="status">
          {active && (
            <p className={styles.running}>
              <Mark kind="busy" />
              <span>
                <strong>{active.status === "queued" ? texts[active.kind].queued : texts[active.kind].running}</strong> You can
                leave this page.{" "}
                {shown && `The last run took ${runTime(shown)}. Until this one is finished, you see the earlier result.`}
              </span>
            </p>
          )}
          {newest && newest.id === watchedId && newest.status === "done" && (
            <p className={styles.running}>
              <Mark kind="done" />
              <strong>{texts[kind].finished}</strong>
            </p>
          )}
        </div>
        {shown && <Origin run={shown} zone={column.timezone} />}
        {!active && blocked && <p>{blocked}</p>}
      </div>
      {!active && !blocked && changes.length > 0 && (
        <p className={styles.notice} role="note">
          <Mark kind="attention" />
          <span>{changes.map((change) => `${change} after this run.`).join(" ")} Run it again.</span>
        </p>
      )}
      {start.error && <Problem title="The run did not start." error={start.error} />}
      {runs.error && <Problem title="The app could not load the runs." error={runs.error} onRetry={() => void runs.refetch()} />}
      {!active && newest?.status === "failed" && (
        <Problem
          title={shown ? "The last run failed. You see the result of an earlier run." : "The last run failed. There is no result yet."}
          error={new Error(newest.error ?? "No reason was recorded.")}
        />
      )}
    </div>
  );
}

function Origin({ run, zone }: { run: Run; zone: string }) {
  const { summary } = run;
  return (
    <p>
      This result is from {formatPlantTime(run.finished_at ?? run.created_at, zone, "minute")}, by {run.created_by}. It uses{" "}
      {summary &&
        `data from ${formatPlantTime(summary.data_start, zone, "day")} to ${formatPlantTime(summary.data_end, zone, "day")} and `}
      rules version {run.rules_version}
      {run.rules_approved ? "." : ", not approved by an engineer. "}
      {!run.rules_approved && <Link to="../method">Check the rules</Link>}
    </p>
  );
}
