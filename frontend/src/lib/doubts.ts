import type { Column, Meaning, Tag } from "../api/types";
import { formatMeasure, formatRough, measureDigits, unitName } from "./format";
import { type Assignment, type MappingDraft, unitLabel, unitsInFile } from "./mapping";
import { convert } from "./units";

/**
 * Wide limits that only show a wrong unit or tag. They are not analysis rules, and they never block the user.
 * Flow meters of a column normally agree within a few percent. An exchange of distillate and reflux, or lb/h in place
 * of kg/h, gives more than 10%.
 */
const MAX_BALANCE_DIFFERENCE = 0.1;
const STEAM_PER_FEED = { low: 0.01, high: 20 };
const USUAL: Record<string, { low: number; high: number }> = {
  bar: { low: 0.01, high: 150 },
  degC: { low: -100, high: 600 },
};

interface MappedTag {
  tag: Tag;
  meaning: Meaning;
  unit: string;
}

/** Middle of the averages over time, so that a shutdown or a spike does not change it. */
export function typicalValue(tag: Tag): number | null {
  const known = tag.spark.filter((value) => value !== null).sort((a, b) => a - b);
  return known[Math.floor(known.length / 2)] ?? null;
}

const rough = (value: number, unit: string) => `${formatRough(value)} ${unitName(unit)}`;

function inStandardUnit({ meaning, unit }: MappedTag, value: number | null): number | null {
  return value === null ? null : convert(value, unit, meaning.unit);
}

function compositionDoubt(mapped: MappedTag, grades: Column["grades"]): string | null {
  const { tag, meaning } = mapped;
  const highest = inStandardUnit(mapped, tag.maximum);
  if (highest === null || meaning.group !== "quality") return null;
  if (highest > 100) {
    return `The highest result is ${rough(highest, meaning.unit)}. More than 100 wt% is not possible. Check the unit.`;
  }
  const lowestPurity = Math.min(...grades.map((grade) => grade.min_purity));
  if (meaning.id !== "distillate_purity" || highest >= lowestPurity) return null;
  const purity = (value: number) => formatMeasure(value, meaning.unit, measureDigits(meaning.id));
  return (
    `The highest result is ${purity(highest)}. No grade allows less than ${purity(lowestPurity)}, ` +
    "so all product would count as off-spec."
  );
}

function doubtsOfOneTag(mapped: MappedTag, grades: Column["grades"]): string[] {
  const { tag, meaning, unit } = mapped;
  const doubts: string[] = [];

  const inFile = unitsInFile(tag, meaning);
  if (inFile[0] && !inFile.includes(unit)) {
    doubts.push(`The file says ${unitLabel(inFile[0], meaning)}, but you chose ${unitLabel(unit, meaning)}.`);
  }

  const typical = inStandardUnit(mapped, typicalValue(tag));
  const usual = USUAL[meaning.unit];
  if (typical !== null && usual && (typical < usual.low || typical > usual.high)) {
    const reference = meaning.unit === "bar" ? " absolute" : "";
    doubts.push(`${rough(typical, meaning.unit)}${reference} is unusual here. Check the unit.`);
  }

  const composition = compositionDoubt(mapped, grades);
  if (composition) doubts.push(composition);
  return doubts;
}

function doubtsBetweenTags(byMeaning: Map<string, MappedTag>): [tagId: number, text: string][] {
  const find = (meaning: string) => {
    const mapped = byMeaning.get(meaning);
    const value = mapped && inStandardUnit(mapped, typicalValue(mapped.tag));
    return mapped && typeof value === "number" ? { id: mapped.tag.id, unit: mapped.meaning.unit, value } : null;
  };
  const doubts: [number, string][] = [];

  const [feed, distillate, bottoms, steam] = ["feed_flow", "distillate_flow", "bottoms_flow", "steam_flow"].map(find);
  const products = distillate && bottoms ? distillate.value + bottoms.value : null;
  if (feed && products !== null && Math.abs(products - feed.value) > MAX_BALANCE_DIFFERENCE * Math.max(products, feed.value)) {
    doubts.push([
      feed.id,
      `Feed is about ${rough(feed.value, feed.unit)}, but distillate plus bottoms is about ${rough(products, feed.unit)}. ` +
        "Check the tag and the unit of these three flows.",
    ]);
  } else if (steam && feed && feed.value > 0) {
    // With a wrong feed, this ratio would blame the steam tag.
    const ratio = steam.value / feed.value;
    if (ratio < STEAM_PER_FEED.low || ratio > STEAM_PER_FEED.high) {
      doubts.push([
        steam.id,
        `Steam is about ${rough(steam.value, steam.unit)} for ${rough(feed.value, feed.unit)} of feed. Check the tag and the unit.`,
      ]);
    }
  }

  const [top, bottom] = ["top_temperature", "bottom_temperature"].map(find);
  if (top && bottom && bottom.value < top.value) {
    doubts.push([
      bottom.id,
      `The bottom (${rough(bottom.value, bottom.unit)}) is colder than the top (${rough(top.value, top.unit)}). ` +
        "Check if the two tags are exchanged.",
    ]);
  }
  return doubts;
}

/** Signs that a tag has the wrong meaning or unit, by tag id. The API accepts such a mapping, so the engineer must look. */
export function findDoubts(
  draft: MappingDraft,
  tags: Tag[],
  meanings: Meaning[],
  grades: Column["grades"],
): Map<number, string[]> {
  const byMeaning = new Map<string, MappedTag>();
  const doubts = new Map<number, string[]>();
  const add = (id: number, texts: string[]) => {
    if (texts.length > 0) doubts.set(id, [...(doubts.get(id) ?? []), ...texts]);
  };
  for (const tag of tags) {
    const assignment: Assignment | undefined = draft.get(tag.id);
    const meaning = meanings.find(({ id }) => id === assignment?.meaning);
    if (!assignment?.unit || !meaning) continue;
    const mapped = { tag, meaning, unit: assignment.unit };
    byMeaning.set(meaning.id, mapped);
    add(tag.id, doubtsOfOneTag(mapped, grades));
  }
  for (const [id, text] of doubtsBetweenTags(byMeaning)) add(id, [text]);
  return doubts;
}
