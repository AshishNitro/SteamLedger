import type { Meaning, Tag } from "../api/types";
import { unitName } from "./format";

export interface Assignment {
  meaning: string;
  unit: string;
}

/** Tag id to its meaning and unit. A tag that is not in the map has no meaning. */
export type MappingDraft = ReadonlyMap<number, Assignment>;

export function draftFromTags(tags: Tag[]): MappingDraft {
  const draft = new Map<number, Assignment>();
  for (const tag of tags) {
    if (tag.meaning) draft.set(tag.id, { meaning: tag.meaning, unit: tag.unit ?? "" });
  }
  return draft;
}

/** The units that the plant's own files can mean for this tag, the most likely one first. "bar" can also be bar(g). */
export function unitsInFile(tag: Tag, meaning: Meaning): string[] {
  return tag.known_units.filter((unit) => meaning.units.includes(unit));
}

const isGauge = (unit: string) => unit.endsWith("(g)");

/** The name of a unit in the list of one meaning. Where a pressure can be gauge or absolute, both are marked. */
export function unitLabel(unit: string, { units }: Meaning): string {
  return units.some(isGauge) && !isGauge(unit) ? `${unitName(unit)}(a)` : unitName(unit);
}

export function withSuggestions(draft: MappingDraft, tags: Tag[]): MappingDraft {
  const next = new Map(draft);
  const used = new Set([...draft.values()].map((assignment) => assignment.meaning));
  for (const tag of tags) {
    if (!tag.suggestion || next.has(tag.id) || used.has(tag.suggestion.meaning)) continue;
    next.set(tag.id, { meaning: tag.suggestion.meaning, unit: tag.suggestion.unit ?? "" });
    used.add(tag.suggestion.meaning);
  }
  return next;
}

const isSame = (a: Assignment | undefined, b: Assignment | undefined) => a?.meaning === b?.meaning && a?.unit === b?.unit;

export function sameDraft(a: MappingDraft, b: MappingDraft): boolean {
  return a.size === b.size && [...a].every(([id, assignment]) => isSame(assignment, b.get(id)));
}

/** Moves a draft to a newer mapping: what the user changed stays, and the rest comes from the new tags. */
export function onNewTags(draft: MappingDraft, before: Tag[], after: Tag[]): MappingDraft {
  const old = draftFromTags(before);
  const next = new Map(draftFromTags(after));
  for (const { id } of after) {
    const own = draft.get(id);
    if (isSame(own, old.get(id))) continue;
    if (own) next.set(id, own);
    else next.delete(id);
  }
  return next;
}

export interface RowProblem {
  field: "meaning" | "unit";
  text: string;
}

interface MappingCheck {
  problems: Map<number, RowProblem>;
  missingRequired: Meaning[];
}

export function checkMapping(draft: MappingDraft, meanings: Meaning[]): MappingCheck {
  const tagsByMeaning = new Map<string, number[]>();
  for (const [id, { meaning }] of draft) tagsByMeaning.set(meaning, [...(tagsByMeaning.get(meaning) ?? []), id]);

  const problems = new Map<number, RowProblem>();
  for (const [id, { meaning, unit }] of draft) {
    if ((tagsByMeaning.get(meaning)?.length ?? 0) > 1) {
      problems.set(id, { field: "meaning", text: "Another tag has this meaning. Keep one." });
    } else if (!unit) {
      problems.set(id, { field: "unit", text: "Choose a unit." });
    }
  }
  return { problems, missingRequired: meanings.filter((m) => m.required && !tagsByMeaning.has(m.id)) };
}
