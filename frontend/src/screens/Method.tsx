import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import { useApproveRules, useMe, useRules, useRuns, useSaveRules } from "../api/queries";
import type { Column, RuleField, Rules, RuleSet } from "../api/types";
import { unitName } from "../lib/format";
import { formatPlantTime } from "../lib/plantTime";
import { Dialog } from "../ui/Dialog";
import { Field } from "../ui/Field";
import { LeaveWarning } from "../ui/LeaveWarning";
import { Loaded } from "../ui/Loaded";
import { Mark } from "../ui/Mark";
import { Problem } from "../ui/Problem";
import { ScreenTitle } from "../ui/ScreenTitle";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { useColumnContext } from "./ColumnLayout";
import styles from "./Method.module.css";

const ruleValue = (value: number | undefined) =>
  value === undefined ? "Not set" : value.toLocaleString("en-GB", { maximumFractionDigits: 4 });

/** What each step of the method does, and what a change of its limits does to the result. */
const groupHelp: Record<string, string> = {
  "Data quality": "Data that fails a limit is not used. Stricter limits leave less time with a result.",
  "Stable periods": "Only steady operation is compared. Stricter limits give fewer periods.",
  Comparison: "Each period is compared with similar earlier periods. Smaller differences make the comparison fairer, but more periods get no result.",
  "Expected range": "The range lies around the median of the comparable periods. A wider range gives fewer deviations.",
  Deviations: "These limits decide which high periods you see. With higher limits, small increases stay hidden.",
};

export function Method() {
  const column = useColumnContext();
  const rules = useRules(column.id);
  const [draft, setDraft] = useState<Draft | null>(null);
  return (
    <>
      <ScreenTitle
        title="Method"
        intro="The app compares each stable period with earlier periods that had the same grade and similar feed, pressure, and feed composition. These limits control every step."
      />
      <Loaded query={rules} what="the rules">
        {(loaded) => (
          <>
            {!draft && <Approval column={column} rules={loaded} />}
            <RuleForm column={column} rules={loaded} draft={draft} onDraft={setDraft} />
            <History column={column} rules={loaded} />
          </>
        )}
      </Loaded>
    </>
  );
}

function Approval({ column, rules: { current } }: { column: Column; rules: Rules }) {
  const me = useMe();
  const approve = useApproveRules(column.id);
  const [asking, setAsking] = useState(false);
  if (current.approved_at) {
    return (
      <div className={styles.approval}>
        <Mark kind="done" />
        <p>
          Version {current.version} approved by {current.approved_by} on{" "}
          {formatPlantTime(current.approved_at, column.timezone, "minute")}. <RunAgain column={column} rules={current} />
        </p>
      </div>
    );
  }
  return (
    <div className={styles.approval} data-open="true">
      <Mark kind="attention" />
      <p>
        <strong>Version {current.version} is not approved by an engineer.</strong>{" "}
        {current.version === 1 && "It uses starting values. "}A process engineer who knows this column must check the limits
        before anyone relies on a result. <RunAgain column={column} rules={current} />
      </p>
      <button onClick={() => setAsking(true)}>Approve version {current.version}</button>
      {asking && (
        <Dialog title={`Approve version ${current.version}?`} onClose={() => setAsking(false)}>
          <div className={ui.form}>
            <p>
              You confirm that you checked these limits for {column.name}. The app records your name, {me.data?.name}, and the
              time.
            </p>
            {approve.error && <Problem title="The approval was not saved." error={approve.error} />}
            <div className={ui.formEnd}>
              <button data-kind="primary" disabled={approve.isPending}
                onClick={() => approve.mutate(current.id, { onSuccess: () => setAsking(false) })}>
                Approve rules
              </button>
            </div>
          </div>
        </Dialog>
      )}
    </div>
  );
}

/** New rules and an approval reach the deviations only with a new analysis. */
function RunAgain({ column, rules }: { column: Column; rules: RuleSet }) {
  const runs = useRuns(column.id);
  const latest = runs.data?.find(({ kind, status }) => kind === "full" && status === "done");
  if (!latest) return null;
  if (latest.rules_version === rules.version && latest.rules_approved === Boolean(rules.approved_at)) return null;
  return (
    <>
      The newest analysis does not use this yet. <Link to="../deviations">Run the analysis again</Link>
    </>
  );
}

/** The text in each input field, by rule. */
type Draft = Record<string, string>;

interface RuleFormProps {
  column: Column;
  rules: Rules;
  draft: Draft | null;
  onDraft: (draft: Draft | null) => void;
}

function RuleForm({ column, rules: { fields, current }, draft, onDraft }: RuleFormProps) {
  const save = useSaveRules(column.id);
  const [note, setNote] = useState("");

  const isChanged = ({ id }: RuleField) => draft !== null && Number(draft[id]) !== current.values[id];
  const changed = fields.filter(isChanged);
  const close = () => {
    onDraft(null);
    setNote("");
    save.reset();
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!draft) return;
    const values = Object.fromEntries(Object.entries(draft).map(([id, text]) => [id, Number(text)]));
    save.mutate({ values, note }, { onSuccess: close });
  };

  return (
    <Section
      title={`Rules, version ${current.version}`}
      intro="A change makes a new version that needs approval again. It applies to the next analysis. Earlier results keep the version they used."
      actions={
        !draft && (
          <button onClick={() => onDraft(Object.fromEntries(fields.map(({ id }) => [id, String(current.values[id])])))}>
            Edit rules
          </button>
        )
      }
    >
      <form onSubmit={submit}>
        <LeaveWarning unsaved={changed.length > 0} text="Your changes of the rules are not saved." />
        <div className={styles.groups}>
          {[...Map.groupBy(fields, (field) => field.group)].map(([group, members]) => (
            <fieldset key={group} className={styles.group}>
              <legend>{group}</legend>
              {groupHelp[group] && <p>{groupHelp[group]}</p>}
              {members.map((field) => (
                <Rule
                  key={field.id}
                  field={field}
                  value={current.values[field.id]}
                  text={draft?.[field.id]}
                  isChanged={isChanged(field)}
                  onChange={(text) => onDraft({ ...draft, [field.id]: text })}
                />
              ))}
            </fieldset>
          ))}
        </div>
        {draft && (
          <div className={styles.save}>
            <Field label="Why do you change the rules? (optional)">
              {(ids) => <input {...ids} maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} />}
            </Field>
            {save.error && <Problem title="The rules were not saved." error={save.error} />}
            <div className={ui.formEnd}>
              <button type="submit" data-kind="primary" disabled={changed.length === 0 || save.isPending}>
                Save as version {current.version + 1}
              </button>
              <button type="button" onClick={close}>
                Cancel
              </button>
              <span className={ui.note} role="status">
                {changed.length === 0 ? "Nothing changed yet." : `Changed: ${changed.map((field) => field.label).join(", ")}.`}
              </span>
            </div>
          </div>
        )}
      </form>
    </Section>
  );
}

interface RuleProps {
  field: RuleField;
  value: number | undefined;
  /** What the user typed. Without it, the rule is only shown. */
  text: string | undefined;
  isChanged: boolean;
  onChange: (text: string) => void;
}

function Rule({ field, value, text, isChanged, onChange }: RuleProps) {
  const { id, label, help, minimum, maximum } = field;
  const unit = unitName(field.unit);
  const helpId = `${id}-help`;
  return (
    <div className={styles.rule}>
      <div>
        <label htmlFor={id}>{label}</label>
        <small id={helpId}>
          {help}
          {text !== undefined && ` From ${ruleValue(minimum)} to ${ruleValue(maximum)} ${unit}.`}
          {isChanged && <strong> Before: {ruleValue(value)}.</strong>}
        </small>
      </div>
      {text === undefined ? (
        <output id={id} className={styles.value}>
          <strong>{ruleValue(value)}</strong> {unit}
        </output>
      ) : (
        <span className={styles.value}>
          <input id={id} aria-describedby={helpId} type="number" required min={minimum} max={maximum} step="any" value={text}
            onChange={(event) => onChange(event.target.value)}
            // Edge changes a focused number while the user scrolls the page.
            onWheel={(event) => event.currentTarget.blur()} />
          {unit}
        </span>
      )}
    </div>
  );
}

function changesIn(version: RuleSet, before: RuleSet | undefined, fields: RuleField[]): string {
  if (!before) return "Starting values";
  return fields
    .filter(({ id }) => version.values[id] !== before.values[id])
    .map(({ id, label, unit }) => `${label}: ${ruleValue(before.values[id])} to ${ruleValue(version.values[id])} ${unitName(unit)}`)
    .join("; ");
}

function History({ column, rules: { fields, history } }: { column: Column; rules: Rules }) {
  return (
    <Section title="Version history">
      <table className={ui.cards}>
        <thead>
          <tr>
            <th>Version</th>
            <th>Saved</th>
            <th>Changes</th>
            <th>Reason</th>
            <th>Approval</th>
          </tr>
        </thead>
        <tbody>
          {history.map((version, index) => (
            <tr key={version.id}>
              <td data-label="Version">{version.version}</td>
              <td data-label="Saved">
                {formatPlantTime(version.created_at, column.timezone, "minute")} by {version.created_by}
              </td>
              <td data-label="Changes">{changesIn(version, history[index + 1], fields)}</td>
              <td data-label="Reason">{version.note || "Not given"}</td>
              <td data-label="Approval">
                {version.approved_at
                  ? `${version.approved_by}, ${formatPlantTime(version.approved_at, column.timezone, "day")}`
                  : "Not approved"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}
