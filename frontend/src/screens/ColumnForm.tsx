import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";
import { useCreateColumn, useEvents, useMeta, useUpdateColumn } from "../api/queries";
import type { Column, ColumnInput, Site } from "../api/types";
import { Dialog } from "../ui/Dialog";
import { Field } from "../ui/Field";
import { Mark } from "../ui/Mark";
import { Problem } from "../ui/Problem";
import ui from "../ui/ui.module.css";
import styles from "./screens.module.css";

interface GradeRow {
  key: number;
  name: string;
  purity: string;
}

interface FormProps {
  column: Column | null;
  /** Grades that the events of the column refer to by name. */
  gradesInEvents?: string[];
  saving: boolean;
  error: Error | null;
  onSave: (input: ColumnInput) => void;
}

function ColumnForm({ column, gradesInEvents = [], saving, error, onSave }: FormProps) {
  const meta = useMeta();
  const [name, setName] = useState(column?.name ?? "");
  const [product, setProduct] = useState(column?.product ?? "");
  const [timezone, setTimezone] = useState(Intl.DateTimeFormat().resolvedOptions().timeZone);
  const [grades, setGrades] = useState<GradeRow[]>(
    column?.grades.map((grade, key) => ({ key, name: grade.name, purity: String(grade.min_purity) })) ?? [
      { key: 0, name: "", purity: "" },
    ],
  );
  const [initialGrade, setInitialGrade] = useState(column?.initial_grade ?? "");
  const [labLag, setLabLag] = useState(String(column?.lab_lag_minutes ?? 0));
  const [steamCost, setSteamCost] = useState(column?.steam_cost_per_t?.toString() ?? "");
  const [currency, setCurrency] = useState(column?.currency ?? "");

  const firstGrade = grades.some((grade) => grade.name === initialGrade) ? initialGrade : (grades[0]?.name ?? "");

  const lostGrades = [...new Set(gradesInEvents)].filter((used) => !grades.some((grade) => grade.name.trim() === used));

  const zones = column ? [column.timezone] : (meta.data?.timezones ?? []);
  const chosenZone = column?.timezone ?? (zones.includes(timezone) ? timezone : "");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSave({
      name,
      product,
      timezone: chosenZone,
      grades: grades.map((grade) => ({ name: grade.name, min_purity: Number(grade.purity) })),
      initial_grade: firstGrade,
      lab_lag_minutes: Number(labLag),
      steam_cost_per_t: steamCost === "" ? null : Number(steamCost),
      currency: steamCost === "" ? null : currency.toUpperCase(),
    });
  };

  return (
    <form className={ui.form} onSubmit={submit}>
      <div className={ui.formRow}>
        <Field label="Column name" hint="For example C-201.">
          {(ids) => <input {...ids} required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Field label="Product" hint="The top product, for example methanol.">
          {(ids) => (
            <input {...ids} required maxLength={120} value={product} onChange={(e) => setProduct(e.target.value)} />
          )}
        </Field>
      </div>
      <Field
        label="Plant time zone"
        hint={
          column
            ? "The time zone is fixed after a column is created."
            : "The app reads all times in your files in this zone. You cannot change it later."
        }
      >
        {(ids) => (
          <select {...ids} required disabled={column !== null} value={chosenZone}
            onChange={(e) => setTimezone(e.target.value)}>
            <option value="" disabled>Choose a time zone</option>
            {zones.map((zone) => <option key={zone}>{zone}</option>)}
          </select>
        )}
      </Field>
      <GradeFields grades={grades} onChange={setGrades} />
      {lostGrades.length > 0 && (
        <p className={styles.caution}>
          <Mark kind="attention" />
          <span>
            Events that change to {lostGrades.join(", ")} will not match a grade any more. Edit
            these events after you save. Until then, the app gives no result for that time.
          </span>
        </p>
      )}
      <div className={ui.formRow}>
        {grades.length > 1 && (
          <Field label="Grade at the start of the data" hint="The app uses it until the first grade change.">
            {(ids) => (
              <select {...ids} value={firstGrade} onChange={(e) => setInitialGrade(e.target.value)}>
                {grades.map((grade) => <option key={grade.key}>{grade.name}</option>)}
              </select>
            )}
          </Field>
        )}
        <Field label="Laboratory lag, minutes" hint="Time that the product needs from the column to the sample point. 0 means no delay.">
          {(ids) => (
            <input {...ids} type="number" min="0" max="1440" required value={labLag}
              onChange={(e) => setLabLag(e.target.value)} />
          )}
        </Field>
      </div>
      <div className={ui.formRow}>
        <Field
          label="Steam cost per tonne (optional)"
          hint="If you leave it empty, the app shows excess steam in tonnes, without a value in money. You can add it later."
        >
          {(ids) => (
            <input {...ids} type="number" step="any" min="0" max="10000" value={steamCost}
              onChange={(e) => setSteamCost(e.target.value)} />
          )}
        </Field>
        <Field label="Currency" hint="Three letters, for example EUR.">
          {(ids) => (
            <input {...ids} pattern="[A-Za-z]{3}" title="Three letters, for example EUR" required={steamCost !== ""}
              disabled={steamCost === ""} value={currency} onChange={(e) => setCurrency(e.target.value)} />
          )}
        </Field>
      </div>
      {error && <Problem title="The column was not saved." error={error} />}
      <div className={ui.formEnd}>
        <button type="submit" data-kind="primary" disabled={saving}>
          {column ? "Save settings" : "Create column"}
        </button>
      </div>
    </form>
  );
}

/** A share, such as 0.995 in place of 99.5, would make all product count as on-spec. */
function ShareHint({ purity }: { purity: string }) {
  const share = Number(purity);
  if (share <= 0 || share > 1) return null;
  const percent = Number((share * 100).toFixed(4));
  return (
    <p className={styles.caution} role="status">
      <Mark kind="attention" />
      {`${purity} wt% is very low. For ${percent}%, enter ${percent}.`}
    </p>
  );
}

function GradeFields({ grades, onChange }: { grades: GradeRow[]; onChange: (grades: GradeRow[]) => void }) {
  const change = (key: number, value: Partial<GradeRow>) =>
    onChange(grades.map((grade) => (grade.key === key ? { ...grade, ...value } : grade)));
  const remove = (key: number) => onChange(grades.filter((grade) => grade.key !== key));
  const add = () => onChange([...grades, { key: Math.max(...grades.map((grade) => grade.key)) + 1, name: "", purity: "" }]);
  return (
    <fieldset className={styles.grades}>
      <legend>Product grades</legend>
      <p className={ui.note}>
        Product counts as on-spec when the laboratory result reaches the lowest purity. The app compares steam use only within
        one grade.
      </p>
      <div aria-hidden="true">
        <span>Name</span>
        <span>Lowest purity, wt%</span>
      </div>
      {grades.map((grade, index) => (
        <div key={grade.key}>
          <input aria-label={`Grade ${index + 1} name`} required maxLength={120} value={grade.name}
            onChange={(e) => change(grade.key, { name: e.target.value })} />
          <input aria-label={`Grade ${index + 1} lowest purity in weight percent`} type="number" step="any" min="0.0001"
            max="100" required value={grade.purity} onChange={(e) => change(grade.key, { purity: e.target.value })} />
          <button type="button" data-kind="quiet" aria-label={`Remove grade ${index + 1}`} disabled={grades.length === 1}
            onClick={() => remove(grade.key)}>
            Remove
          </button>
          <ShareHint purity={grade.purity} />
        </div>
      ))}
      <button type="button" data-kind="quiet" onClick={add}>
        Add grade
      </button>
    </fieldset>
  );
}

export function CreateColumnDialog({ site, onClose }: { site: Site; onClose: () => void }) {
  const create = useCreateColumn(site.id);
  const navigate = useNavigate();
  return (
    <Dialog title={`Add a column to ${site.name}`} onClose={onClose}>
      <ColumnForm column={null} saving={create.isPending} error={create.error}
        onSave={(input) => create.mutate(input, { onSuccess: (column) => void navigate(`/columns/${column.id}/import`) })} />
    </Dialog>
  );
}

export function EditColumnDialog({ column, onClose }: { column: Column; onClose: () => void }) {
  const update = useUpdateColumn(column.id);
  const events = useEvents(column.id);
  return (
    <Dialog title="Column settings" onClose={onClose}>
      <p className={styles.dialogNote}>
        A change applies to the next analysis. Earlier results keep the settings they used.
      </p>
      <ColumnForm column={column} gradesInEvents={events.data?.flatMap(({ grade }) => grade ?? [])} saving={update.isPending} error={update.error}
        onSave={(input) => update.mutate(input, { onSuccess: onClose })} />
    </Dialog>
  );
}
