import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import { useCreateSite, useDeleteColumn, useDeleteSite, useSites } from "../api/queries";
import type { ColumnSummary, Site } from "../api/types";
import { formatMeasure, formatShare } from "../lib/format";
import { formatPlantTime } from "../lib/plantTime";
import { openTasks } from "../lib/setup";
import { Dialog } from "../ui/Dialog";
import { Field } from "../ui/Field";
import { Loaded } from "../ui/Loaded";
import { Mark } from "../ui/Mark";
import { Problem } from "../ui/Problem";
import { ScreenTitle } from "../ui/ScreenTitle";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { CreateColumnDialog } from "./ColumnForm";
import { OpenTasks } from "./OpenTasks";
import styles from "./screens.module.css";

export function Columns() {
  const sites = useSites();
  const [addingSite, setAddingSite] = useState(false);
  return (
    <main className={styles.page}>
      <ScreenTitle
        title="Columns"
        intro="Each column compares its steam use with its own past operation."
        actions={<button onClick={() => setAddingSite(true)}>Add site</button>}
      />
      <Loaded query={sites} what="your sites">
        {(list) =>
          list.length === 0 ? (
            <Section title="Start with a site">
              <div className={ui.empty}>
                <p>A site is one plant. Add a site, then add the distillation column that you want to check.</p>
                <button data-kind="primary" onClick={() => setAddingSite(true)}>
                  Add site
                </button>
              </div>
            </Section>
          ) : (
            list.map((site) => <SiteSection key={site.id} site={site} />)
          )
        }
      </Loaded>
      {addingSite && <AddSiteDialog onClose={() => setAddingSite(false)} />}
    </main>
  );
}

function SiteSection({ site }: { site: Site }) {
  const [adding, setAdding] = useState(false);
  const [deletingSite, setDeletingSite] = useState(false);
  const [columnToDelete, setColumnToDelete] = useState<ColumnSummary | null>(null);
  return (
    <Section
      title={site.name}
      intro={site.location}
      actions={
        <div className={styles.siteActions}>
          <button onClick={() => setAdding(true)}>Add column</button>
          <button data-kind="quiet" aria-label={`Delete site ${site.name}`} onClick={() => setDeletingSite(true)}>
            Delete
          </button>
        </div>
      }
    >
      {site.columns.length === 0 ? (
        <p className={ui.empty}>This site has no columns yet.</p>
      ) : (
        <ul className={styles.columnList}>
          {site.columns.map((column) => (
            <ColumnRow key={column.id} column={column} onDelete={() => setColumnToDelete(column)} />
          ))}
        </ul>
      )}
      {adding && <CreateColumnDialog site={site} onClose={() => setAdding(false)} />}
      {deletingSite && <DeleteSiteDialog site={site} onClose={() => setDeletingSite(false)} />}
      {columnToDelete && <DeleteColumnDialog column={columnToDelete} onClose={() => setColumnToDelete(null)} />}
    </Section>
  );
}

function ColumnRow({ column, onDelete }: { column: ColumnSummary; onDelete: () => void }) {
  const tasks = openTasks(column.setup, column.open_deviations);
  const facts = [
    ["Steam above expected", column.excess_steam_t === null ? null : formatMeasure(column.excess_steam_t, "t", 0)],
    ["Watch items", column.watch_items],
    ["Off-spec warnings", column.off_spec_warnings],
    ["Usable operating time", column.usable_share === null ? null : formatShare(column.usable_share)],
  ] as const;
  return (
    <li>
      <div>
        <Link to={`/columns/${column.id}`}>{column.name}</Link>
        <p>{column.product}</p>
        <div className={styles.columnMeta}>
          {column.data_note && <span className={styles.dataNote}>{column.data_note}</span>}
          <button data-kind="quiet" aria-label={`Delete column ${column.name}`} onClick={onDelete}>
            Delete
          </button>
        </div>
      </div>
      <dl>
        <div>
          <dt>To do</dt>
          <dd>
            {tasks.length > 0 ? (
              <OpenTasks tasks={tasks} columnPath={`/columns/${column.id}`} />
            ) : (
              <span className={styles.withMark}>
                <Mark kind="done" />
                All deviations are reviewed
              </span>
            )}
          </dd>
        </div>
        {column.latest_run_id ? (
          facts.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value ?? "No data"}</dd>
            </div>
          ))
        ) : (
          <div className={styles.noResult}>
            <dt>Steam use</dt>
            <dd>No result yet. The first analysis gives one.</dd>
          </div>
        )}
        <div>
          <dt>Data</dt>
          <dd>
            {column.data_start && column.data_end
              ? `${formatPlantTime(column.data_start, column.timezone, "day")} to ${formatPlantTime(column.data_end, column.timezone, "day")}`
              : "No files yet"}
          </dd>
        </div>
      </dl>
    </li>
  );
}

function AddSiteDialog({ onClose }: { onClose: () => void }) {
  const create = useCreateSite();
  const [name, setName] = useState("");
  const [location, setLocation] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate({ name, location }, { onSuccess: onClose });
  };
  return (
    <Dialog title="Add a site" onClose={onClose}>
      <form className={ui.form} onSubmit={submit}>
        <Field label="Site name">
          {(ids) => <input {...ids} required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Field label="Location (optional)">
          {(ids) => <input {...ids} maxLength={120} value={location} onChange={(e) => setLocation(e.target.value)} />}
        </Field>
        {create.error && <Problem title="The site was not saved." error={create.error} />}
        <div className={ui.formEnd}>
          <button type="submit" data-kind="primary" disabled={create.isPending}>
            Add site
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function DeleteSiteDialog({ site, onClose }: { site: Site; onClose: () => void }) {
  const remove = useDeleteSite();
  const count = site.columns.length;
  return (
    <Dialog title="Delete this site?" onClose={onClose}>
      <div className={ui.form}>
        <p>
          {count === 0
            ? `The app removes ${site.name}. This site has no columns.`
            : `The app removes ${site.name} and ${count === 1 ? "its column" : `all ${count} columns`}, including all uploaded files, events, and analyses.`}
        </p>
        {remove.error && <Problem title="The site was not deleted." error={remove.error} />}
        <div className={ui.formEnd}>
          <button
            data-kind="primary"
            disabled={remove.isPending}
            onClick={() => remove.mutate(site.id, { onSuccess: onClose })}
          >
            Delete site
          </button>
          <button onClick={onClose}>Keep site</button>
        </div>
      </div>
    </Dialog>
  );
}

function DeleteColumnDialog({ column, onClose }: { column: ColumnSummary; onClose: () => void }) {
  const remove = useDeleteColumn();
  return (
    <Dialog title="Delete this column?" onClose={onClose}>
      <div className={ui.form}>
        <p>
          The app removes {column.name} and all uploaded files, tags, events, and analyses that belong to it.
        </p>
        {remove.error && <Problem title="The column was not deleted." error={remove.error} />}
        <div className={ui.formEnd}>
          <button
            data-kind="primary"
            disabled={remove.isPending}
            onClick={() => remove.mutate(column.id, { onSuccess: onClose })}
          >
            Delete column
          </button>
          <button onClick={onClose}>Keep column</button>
        </div>
      </div>
    </Dialog>
  );
}
