import { type ReactNode, useState } from "react";
import { Link } from "react-router";
import { ApiError } from "../api/client";
import { useMeta, useSaveMapping, useTags } from "../api/queries";
import type { Column, Meaning, Tag, TagList } from "../api/types";
import { findDoubts } from "../lib/doubts";
import { count } from "../lib/format";
import {
  type Assignment, checkMapping, draftFromTags, type MappingDraft, onNewTags, type RowProblem, sameDraft, withSuggestions,
} from "../lib/mapping";
import { formatPlantTime } from "../lib/plantTime";
import { ColumnSchematic, type SchematicEntry } from "../schematic/ColumnSchematic";
import { LeaveWarning } from "../ui/LeaveWarning";
import { Loaded } from "../ui/Loaded";
import { Mark } from "../ui/Mark";
import { Problem } from "../ui/Problem";
import { ScreenTitle } from "../ui/ScreenTitle";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { useColumnContext } from "./ColumnLayout";
import { choiceId, TagRow } from "./TagRow";
import styles from "./Tags.module.css";

const schematicKey: { mark: ReactNode; text: string }[] = [
  { mark: <circle cx="6" cy="6" r="4.5" fill="var(--action)" />, text: "Has a tag" },
  { mark: <path d="M6 1 11.5 11H.5Z" fill="var(--caution)" />, text: "Required, no tag" },
  {
    mark: <circle cx="6" cy="6" r="4" fill="var(--sheet)" stroke="var(--line-strong)" strokeWidth="1.5" />,
    text: "Optional, no tag",
  },
];

export function Tags() {
  const column = useColumnContext();
  const meta = useMeta();
  const tags = useTags(column.id);
  return (
    <>
      <ScreenTitle
        title="Tags"
        intro="Tell the app what each tag measures and in which unit. A wrong meaning or unit makes every later result wrong."
      />
      <Loaded query={meta} what="the list of meanings">
        {({ meanings }) => (
          <Loaded query={tags} what="the tags">
            {(list) =>
              list.tags.length === 0 ? (
                <Section title="No tags yet">
                  <div className={ui.empty}>
                    <p>Tags appear here after you import historian data or laboratory results.</p>
                    <Link to="../import">Go to import</Link>
                  </div>
                </Section>
              ) : (
                <TagMapping column={column} list={list} meanings={meanings} onReload={() => void tags.refetch()} />
              )
            }
          </Loaded>
        )}
      </Loaded>
    </>
  );
}

interface MappingProps {
  column: Column;
  list: TagList;
  meanings: Meaning[];
  onReload: () => void;
}

function TagMapping({ column, list, meanings, onReload }: MappingProps) {
  const save = useSaveMapping(column.id);
  const [draft, setDraft] = useState<MappingDraft>(() => draftFromTags(list.tags));
  const [base, setBase] = useState(list);
  const [pointed, setPointed] = useState<string | null>(null);

  if (list.mapping_version !== base.mapping_version) {
    setDraft(onNewTags(draft, base.tags, list.tags));
    setBase(list);
  }

  const { problems, missingRequired } = checkMapping(draft, meanings);
  const doubts = findDoubts(draft, list.tags, meanings, column.grades);
  const suggested = withSuggestions(draft, list.tags);
  const changed = !sameDraft(draft, draftFromTags(list.tags));
  const tagByMeaning = new Map(
    list.tags.flatMap((tag) => {
      const assignment = draft.get(tag.id);
      return assignment ? [[assignment.meaning, tag.name] as const] : [];
    }),
  );

  const assign = (tagId: number, assignment: Assignment | null) => {
    const next = new Map(draft);
    if (assignment) next.set(tagId, assignment);
    else next.delete(tagId);
    setDraft(next);
  };

  const entries = meanings.map(({ id, label, required }): SchematicEntry => {
    const markWithoutTag = required ? "missing" : "optional";
    return { meaning: id, text: label, mark: tagByMeaning.has(id) ? "set" : markWithoutTag };
  });
  const confirmMapping = () => {
    const items = [...draft].map(([tag_id, { meaning, unit }]) => ({ tag_id, meaning, unit }));
    save.mutate({ items, base_version: list.mapping_version });
  };
  const reload = () => {
    save.reset();
    onReload();
  };
  const changedByOther = save.error instanceof ApiError && save.error.status === 409;
  const confirmedAt = list.confirmed_at && formatPlantTime(list.confirmed_at, column.timezone, "minute");

  return (
    <div className={styles.layout}>
      <LeaveWarning unsaved={changed} text="You changed the tags but did not confirm them. If you leave, your changes are lost." />
      <Section
        title="Meaning and unit of each tag"
        intro={
          confirmedAt
            ? `Version ${list.mapping_version}, confirmed by ${list.confirmed_by} on ${confirmedAt}.`
            : "Nobody has confirmed a mapping yet."
        }
        actions={
          suggested.size > draft.size && (
            <button onClick={() => setDraft(suggested)}>Accept {count(suggested.size - draft.size, "suggestion")}</button>
          )
        }
      >
        <div className={ui.scroll}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Tag</th>
                <th>Values</th>
                <th>Meaning</th>
                <th>Unit</th>
              </tr>
            </thead>
            <tbody>
              {list.tags.map((tag) => (
                <TagRow
                  key={tag.id}
                  tag={tag}
                  meanings={meanings}
                  tagByMeaning={tagByMeaning}
                  assignment={draft.get(tag.id) ?? null}
                  problem={problems.get(tag.id)}
                  doubts={doubts.get(tag.id) ?? []}
                  onAssign={(assignment) => assign(tag.id, assignment)}
                  onPoint={setPointed}
                />
              ))}
            </tbody>
          </table>
        </div>
        <div className={styles.confirm}>
          {save.error && (
            <Problem title="The mapping was not saved." error={save.error} retryLabel="Load the new tags and keep my changes"
              onRetry={changedByOther ? reload : undefined} />
          )}
          <ToCheck tags={list.tags} problems={problems} doubts={doubts} />
          <button
            data-kind="primary"
            disabled={!changed || draft.size === 0 || problems.size > 0 || save.isPending}
            onClick={confirmMapping}
          >
            Confirm mapping
          </button>
          <p className={ui.note} role="status">
            {confirmNote(changed, problems.size, missingRequired)}
          </p>
          {!changed && missingRequired.length === 0 && <Link to="../quality">Continue to data quality</Link>}
        </div>
      </Section>
      <Section title="Where the tags sit">
        <div className={ui.scroll}>
          <ColumnSchematic label="Distillation column with the meanings that have a tag" entries={entries} highlight={pointed} />
        </div>
        <ul className={styles.key}>
          {schematicKey.map(({ mark, text }) => (
            <li key={text}>
              <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true">
                {mark}
              </svg>
              {text}
            </li>
          ))}
        </ul>
        {missingRequired.length > 0 && <StillRequired missing={missingRequired} tags={list.tags} draft={draft} />}
      </Section>
    </div>
  );
}

function confirmNote(changed: boolean, problems: number, missing: Meaning[]): string {
  if (problems > 0) return "You can confirm after every used tag has one meaning and a unit.";
  if (!changed) return "No unsaved changes.";
  if (missing.length > 0) {
    const names = missing.map(({ label }) => label.toLowerCase()).join(", ");
    return `You can confirm now and run data checks. The steam analysis needs every required measurement. Still without a tag: ${names}.`;
  }
  return "Look at the usual value and the unit of each tag before you confirm. Earlier results keep the mapping they used.";
}

/** Leads to the rows that block the mapping, or that have an unusual value. */
function ToCheck({ tags, problems, doubts }: { tags: Tag[]; problems: Map<number, RowProblem>; doubts: Map<number, string[]> }) {
  const isBlocked = problems.size > 0;
  const rows = tags.filter(({ id }) => (isBlocked ? problems.has(id) : doubts.has(id)));
  if (rows.length === 0) return null;
  return (
    <div className={styles.toCheck}>
      <Mark kind="attention" />
      <strong>{isBlocked ? "Correct these rows first:" : "Check these values first:"}</strong>
      {rows.map(({ id, name }) => (
        <button key={id} data-kind="quiet" aria-label={`Go to ${name}`}
          onClick={() => document.getElementById(choiceId(id, problems.get(id)?.field ?? "unit"))?.focus()}>
          {name}
        </button>
      ))}
    </div>
  );
}

function StillRequired({ missing, tags, draft }: { missing: Meaning[]; tags: Tag[]; draft: MappingDraft }) {
  const help = (meaning: Meaning): ReactNode => {
    const suggested = tags.find((tag) => tag.suggestion?.meaning === meaning.id && !draft.has(tag.id));
    if (suggested) return `Suggested tag: ${suggested.name}.`;
    if (tags.some((tag) => tag.source === meaning.source)) return meaning.help;
    return (
      <Link to="../import">
        {meaning.source === "lab" ? "Import laboratory results first" : "Import historian data first"}
      </Link>
    );
  };
  return (
    <div className={styles.missing}>
      <h3>Still required</h3>
      <ul>
        {missing.map((meaning) => (
          <li key={meaning.id}>
            <Mark kind="attention" />
            <span>
              <strong>{meaning.label}</strong> {help(meaning)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
