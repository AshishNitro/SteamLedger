import type { QualityIssue, TagHealth, TimeShare } from "../api/types";
import { count } from "./format";

interface Advice {
  text: string;
  link?: { to: string; text: string };
}

/** What an engineer can correct to use more of the time. The other reasons, such as a shutdown, are normal operation. */
const advice: Record<string, Advice> = {
  balance: {
    text: "Feed differs too much from distillate plus bottoms. Check the three flow meters at these times.",
    link: { to: "#balance", text: "See the material balance" },
  },
  bad_data: {
    text: "A sensor that the analysis needs has gaps, or stuck or impossible values. If the historian has better data, import it.",
    link: { to: "#flagged", text: "See the flagged data" },
  },
  no_purity: {
    text: "No laboratory result covers this time. Import the missing results.",
    link: { to: "../import", text: "Go to import" },
  },
  no_composition: {
    text: "No feed composition result covers this time. Import the missing results.",
    link: { to: "../import", text: "Go to import" },
  },
  no_feed: {
    text: "Feed flow is zero, but no shutdown is marked. Add an event if the column was down.",
    link: { to: "../events", text: "Go to events" },
  },
  unknown_grade: {
    text: "An event names a grade without a purity limit. Correct the event, or add the grade in the column settings.",
    link: { to: "../events", text: "Go to events" },
  },
  not_checked: {
    text: "The app cannot check if operation was stable. It needs tags for feed flow, column pressure, and top temperature.",
    link: { to: "../tags", text: "Go to tags" },
  },
  few_comparables: {
    text: "The app found too little earlier operation like this. Older data helps, if you have it.",
    link: { to: "../import", text: "Go to import" },
  },
};

/** Lost time that an engineer can win back, most hours first. A short history is no data problem, so it comes last. */
export function timeToWinBack(shares: TimeShare[]): (TimeShare & Advice)[] {
  const isShortHistory = ({ id }: TimeShare) => Number(id === "few_comparables");
  return shares
    .flatMap((share) => {
      const found = advice[share.id];
      return found && !share.usable && share.hours > 0 ? [{ ...share, ...found }] : [];
    })
    .sort((a, b) => isShortHistory(a) - isShortHistory(b) || b.hours - a.hours);
}

const issueNames: Record<QualityIssue["kind"], string> = {
  gap: "Gap",
  stuck: "Stuck sensor",
  impossible: "Impossible value",
  balance: "Material balance error",
};

/** Flagged times with a label for their kind and tag. Tags that fail at the same time become one entry. */
export function flaggedTimes(issues: QualityIssue[], tags: TagHealth[]) {
  const names = new Map(tags.map(({ tag, label }) => [tag, `${label} (${tag})`]));
  const sameTime = Map.groupBy(issues, ({ kind, start, end }) => `${kind}|${start}|${end}`);
  return [...sameTime.values()].flatMap((members) => {
    const [first] = members;
    if (!first) return [];
    const failed = [...new Set(members.flatMap(({ tag }) => tag ?? []))];
    const where = failed.length > 1 ? count(failed.length, "tag") : failed.map((tag) => names.get(tag) ?? tag)[0];
    const label = where ? `${issueNames[first.kind]}: ${where}` : issueNames[first.kind];
    return [{ label, start: first.start, end: first.end, note: first.message }];
  });
}
