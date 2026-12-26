import type { Meaning, Tag } from "../api/types";
import { typicalValue } from "../lib/doubts";
import { formatMeasure, formatNumber, formatRough, measureDigits, unitName } from "../lib/format";
import { type Assignment, type RowProblem, unitLabel, unitsInFile } from "../lib/mapping";
import { convert } from "../lib/units";
import { Mark } from "../ui/Mark";
import { Sparkline } from "../ui/Sparkline";
import styles from "./Tags.module.css";

const groupNames: Record<Meaning["group"], string> = {
  flow: "Flows",
  steam: "Steam",
  column: "Column",
  quality: "Laboratory",
};

/** The id of the choice that the user must correct or check. */
export const choiceId = (tagId: number, field: RowProblem["field"]) => `${field}-of-tag-${tagId}`;

interface Props {
  tag: Tag;
  meanings: Meaning[];
  tagByMeaning: Map<string, string>;
  assignment: Assignment | null;
  problem: RowProblem | undefined;
  doubts: string[];
  onAssign: (assignment: Assignment | null) => void;
  onPoint: (meaning: string | null) => void;
}

export function TagRow({ tag, meanings, tagByMeaning, assignment, problem, doubts, onAssign, onPoint }: Props) {
  const chosen = meanings.find((meaning) => meaning.id === assignment?.meaning);
  const suggestion = tag.suggestion;
  const suggestedMeaning = meanings.find((meaning) => meaning.id === suggestion?.meaning);

  const chooseMeaning = (id: string) => {
    const meaning = meanings.find((candidate) => candidate.id === id);
    onAssign(meaning ? { meaning: id, unit: unitsInFile(tag, meaning)[0] ?? "" } : null);
  };

  return (
    <tr onMouseEnter={() => onPoint(assignment?.meaning ?? null)} onMouseLeave={() => onPoint(null)}
      onFocus={() => onPoint(assignment?.meaning ?? null)} onBlur={() => onPoint(null)}>
      <td className={styles.tag}>
        <strong>{tag.name}</strong>
        <span>{tag.description || "No description"}</span>
        <span>{tag.file_unit ? `Unit in the file: ${unitName(tag.file_unit)}` : "No unit in the files"}</span>
      </td>
      <td className={styles.values}>
        <Sparkline values={tag.spark} label={`Trend of ${tag.name}`} />
        <Values tag={tag} meaning={chosen} unit={assignment?.unit ?? ""} />
      </td>
      <td className={styles.meaning}>
        <select id={choiceId(tag.id, "meaning")} aria-label={`Meaning of ${tag.name}`} aria-invalid={problem?.field === "meaning"}
          value={assignment?.meaning ?? ""} onChange={(event) => chooseMeaning(event.target.value)}>
          <option value="">Not used</option>
          <MeaningOptions tag={tag} meanings={meanings} tagByMeaning={tagByMeaning} />
        </select>
        {problem?.field === "meaning" && <Warning text={problem.text} />}
        {doubts.map((doubt) => <Warning key={doubt} text={doubt} />)}
        {suggestion && suggestedMeaning && (!assignment || assignment.meaning === suggestion.meaning) && (
          <p className={styles.suggestion}>
            {!assignment && (
              <button onClick={() => onAssign({ meaning: suggestion.meaning, unit: suggestion.unit ?? "" })}>
                Use {suggestedMeaning.label.toLowerCase()}
                {suggestion.unit && ` in ${unitName(suggestion.unit)}`}
              </button>
            )}
            <span>{suggestion.reason}</span>
          </p>
        )}
      </td>
      <td className={styles.unit}>
        <select id={choiceId(tag.id, "unit")} aria-label={`Unit of ${tag.name}`} aria-invalid={problem?.field === "unit"}
          disabled={!assignment} value={assignment?.unit ?? ""}
          onChange={(event) => assignment && onAssign({ ...assignment, unit: event.target.value })}>
          <option value="">Choose</option>
          {chosen?.units.map((unit) => (
            <option key={unit} value={unit}>
              {unitLabel(unit, chosen)}
            </option>
          ))}
        </select>
        {problem?.field === "unit" && <Warning text={problem.text} />}
      </td>
    </tr>
  );
}

function Warning({ text }: { text: string }) {
  return (
    <p className={styles.warning}>
      <Mark kind="attention" />
      <span>{text}</span>
    </p>
  );
}

/** Values with their unit, so that a wrong unit is easy to see. */
function Values({ tag, meaning, unit }: { tag: Tag; meaning: Meaning | undefined; unit: string }) {
  const typical = typicalValue(tag);
  const digits = meaning && measureDigits(meaning.id);
  const shownUnit = unitName(unit || tag.file_unit);
  const range = `Range ${formatNumber(tag.minimum, digits)} to ${formatNumber(tag.maximum, digits)}`;
  if (tag.minimum === null) return <span>No values</span>;
  if (typical === null) return <span>{`${range} ${shownUnit}`}</span>;
  const converted = meaning && unit && unit !== meaning.unit ? convert(typical, unit, meaning.unit) : null;
  return (
    <>
      <span>
        {`Usual ${formatMeasure(typical, shownUnit, digits)}`}
        {meaning && converted !== null && ` = ${formatRough(converted)} ${unitName(meaning.unit)}`}
      </span>
      <span>{range}</span>
    </>
  );
}

/** The meanings that fit the source of this tag, by group. Each one names the other tag that has it now. */
function MeaningOptions({ tag, meanings, tagByMeaning }: Pick<Props, "tag" | "meanings" | "tagByMeaning">) {
  return Object.entries(groupNames).map(([group, name]) => {
    const options = meanings.filter((meaning) => meaning.source === tag.source && meaning.group === group);
    if (options.length === 0) return null;
    return (
      <optgroup key={group} label={name}>
        {options.map((meaning) => {
          const other = tagByMeaning.get(meaning.id);
          return (
            <option key={meaning.id} value={meaning.id}>
              {meaning.label}
              {meaning.required && " (required)"}
              {other !== undefined && other !== tag.name && `, now ${other}`}
            </option>
          );
        })}
      </optgroup>
    );
  });
}
