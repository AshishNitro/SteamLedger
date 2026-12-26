import type { ListedRun, RuleSet, Run, Setup } from "../api/types";

type Inputs = Pick<
  ListedRun,
  "files" | "mapping_version" | "rules_version" | "rules_approved" | "events_changed" | "settings_changed"
>;

/** What changed after a run, so that its result no longer shows the present data and rules. */
export function changesAfter(
  run: Inputs,
  setup: Pick<Setup, "files_imported" | "mapping_version">,
  rules: Pick<RuleSet, "version" | "approved_at"> | undefined,
): string[] {
  const changes: string[] = [];
  const stillThere = run.files.filter((file) => !file.deleted).length;
  if (stillThere < run.files.length) changes.push("A file was deleted");
  if (setup.files_imported > stillThere) changes.push("A file was imported");
  if (run.mapping_version !== setup.mapping_version) changes.push("The tag mapping changed");
  if (rules && rules.version !== run.rules_version) changes.push("The rules changed");
  else if (rules?.approved_at && !run.rules_approved) changes.push("The rules were approved");
  if (run.events_changed) changes.push("The events changed");
  if (run.settings_changed) changes.push("The column settings changed");
  return changes;
}

/** How long a finished run took, from the click to the result. */
export function runTime({ created_at, finished_at }: Pick<Run, "created_at" | "finished_at">): string | null {
  if (!finished_at) return null;
  const seconds = Math.round((Date.parse(finished_at) - Date.parse(created_at)) / 1000);
  return seconds < 90 ? `${Math.max(seconds, 1)} s` : `${Math.round(seconds / 60)} min`;
}
