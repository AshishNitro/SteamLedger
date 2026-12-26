import { useState } from "react";
import { Link, NavLink, Outlet, useOutletContext, useParams } from "react-router";
import { isActive, useColumn, useMeta, useRuns, useTags } from "../api/queries";
import type { Column } from "../api/types";
import { findDoubts } from "../lib/doubts";
import { draftFromTags } from "../lib/mapping";
import { openTasks, type Step, stepNames, stepStates } from "../lib/setup";
import { Loaded } from "../ui/Loaded";
import { Mark } from "../ui/Mark";
import { EditColumnDialog } from "./ColumnForm";
import { OpenTasks } from "./OpenTasks";
import styles from "./screens.module.css";

const steps: Step[] = ["import", "tags", "quality", "events", "deviations", "method"];

export const useColumnContext = () => useOutletContext<Column>();

export function ColumnLayout() {
  const { columnId = "" } = useParams();
  const query = useColumn(columnId);
  // Most screens need the runs. This request starts them beside the column instead of after it.
  useRuns(columnId);
  return (
    <div className={styles.columnPage}>
      <Loaded query={query} what="this column">
        {(column) => <ColumnFrame column={column} />}
      </Loaded>
    </div>
  );
}

/** A mapping with a doubtful unit can be confirmed, so the doubt has to stay visible on every screen. */
function useTagsToCheck(column: Column): number {
  const meta = useMeta();
  const { data } = useTags(column.id);
  if (!meta.data || !data) return 0;
  return findDoubts(draftFromTags(data.tags), data.tags, meta.data.meanings, column.grades).size;
}

function ColumnFrame({ column }: { column: Column }) {
  const [editing, setEditing] = useState(false);
  const tagsToCheck = useTagsToCheck(column);
  const active = useRuns(column.id).data?.find(isActive);
  const states = stepStates(column.setup, column.open_deviations, column.usable_share, tagsToCheck);
  if (active) states[active.kind === "full" ? "deviations" : "quality"] = { state: "busy", note: "Running" };

  return (
    <>
      <div className={styles.columnHeader}>
        <p>
          <Link to="/">All columns</Link> <span aria-hidden="true">/</span> <strong>{column.name}</strong>
        </p>
        <span>{column.site_name}</span>
        <span>{column.product}</span>
        <span>Times in {column.timezone}</span>
        {column.data_note && <span className={styles.dataNote}>{column.data_note}</span>}
        <button data-kind="quiet" onClick={() => setEditing(true)}>
          Column settings
        </button>
      </div>
      {column.latest_run_id === null && (
        <section className={styles.beforeAnalysis} aria-labelledby="before-analysis">
          <h2 id="before-analysis">Before the first analysis</h2>
          {column.active_run_id ? (
            <p className={styles.withMark}>
              <Mark kind="busy" />
              The analysis or the data checks are running.
            </p>
          ) : (
            <OpenTasks tasks={openTasks(column.setup, null, tagsToCheck)} columnPath={`/columns/${column.id}`} />
          )}
        </section>
      )}
      <div className={styles.columnBody}>
        <nav className={styles.steps} aria-label="Column">
          <ul>
            {steps.map((step) => (
              <li key={step}>
                <NavLink to={step}>
                  <Mark kind={states[step].state} />
                  <span>
                    {stepNames[step]}
                    <small>{states[step].note}</small>
                  </span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <main className={styles.screen}>
          <Outlet context={column} />
        </main>
      </div>
      {editing && <EditColumnDialog column={column} onClose={() => setEditing(false)} />}
    </>
  );
}
