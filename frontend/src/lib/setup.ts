import type { Setup } from "../api/types";
import { count, formatShare } from "./format";

export type Step = "import" | "tags" | "quality" | "events" | "deviations" | "method";
export type StepState = { state: "todo" | "busy" | "attention" | "done" | "none"; note: string };

export const stepNames: Record<Step, string> = {
  import: "Import",
  tags: "Tags",
  quality: "Data quality",
  events: "Events",
  deviations: "Deviations",
  method: "Method",
};

function importState(setup: Setup): StepState {
  if (setup.files_pending > 0) return { state: "busy", note: `${count(setup.files_pending, "file")} in progress` };
  if (setup.files_failed > 0) return { state: "attention", note: `${count(setup.files_failed, "file")} failed` };
  if (setup.files_imported > 0) return { state: "done", note: count(setup.files_imported, "file") };
  return { state: "todo", note: "No files yet" };
}

function tagState(setup: Setup, toCheck: number): StepState {
  if (setup.files_imported === 0) return { state: "none", note: "Needs a file" };
  if (setup.missing_required.length > 0) {
    return { state: "todo", note: `${setup.missing_required.length} required missing` };
  }
  if (toCheck > 0) return { state: "attention", note: `${toCheck} to check` };
  return { state: "done", note: `${setup.tags_mapped} mapped` };
}

function qualityState(setup: Setup, usableShare: number | null): StepState {
  if (usableShare !== null) return { state: "done", note: `${formatShare(usableShare)} usable` };
  return { state: "none", note: setup.can_check_quality ? "Ready to check" : "Needs tags" };
}

function deviationState(setup: Setup, open: number | null): StepState {
  if (setup.missing_required.length > 0) return { state: "none", note: "Needs tags" };
  if (!setup.can_analyze) return { state: "none", note: "Waits for a file" };
  if (open === null) return { state: "todo", note: "Not analyzed yet" };
  return open > 0 ? { state: "attention", note: `${open} to review` } : { state: "done", note: "All reviewed" };
}

/** `tagsToCheck` is the number of tags with a unit or a value that does not fit. */
export function stepStates(
  setup: Setup,
  openDeviations: number | null,
  usableShare: number | null,
  tagsToCheck = 0,
): Record<Step, StepState> {
  return {
    import: importState(setup),
    tags: tagState(setup, tagsToCheck),
    quality: qualityState(setup, usableShare),
    events: { state: "none", note: setup.events > 0 ? count(setup.events, "event") : "None marked" },
    deviations: deviationState(setup, openDeviations),
    method: { state: "none", note: "Rules" },
  };
}

export interface OpenTask {
  step: Step;
  state: StepState["state"];
  text: string;
  /** The place on the screen of this step, as the end of an address. */
  place: string;
}

export const failedFile = "failed";

/** What the user still has to do, in the order of the work. `openDeviations` is null before the first analysis. */
export function openTasks(setup: Setup, openDeviations: number | null, tagsToCheck = 0): OpenTask[] {
  const tasks: OpenTask[] = [];
  const add = (step: Step, state: StepState["state"], text: string, place = "") => tasks.push({ step, state, text, place });
  const missing = setup.missing_required.length;

  if (setup.files_imported + setup.files_pending + setup.files_failed === 0) {
    add("import", "todo", "Import historian data and laboratory results");
  }
  if (setup.files_failed > 0) {
    add("import", "attention", `Correct or delete ${count(setup.files_failed, "failed file")}`, `#${failedFile}`);
  }
  if (setup.files_pending > 0) add("import", "busy", `Wait for ${count(setup.files_pending, "file")} in progress`);
  if (missing > 0 && setup.files_imported > 0) {
    add("tags", "todo", `Choose tags for ${count(missing, "required measurement")}`);
  }
  if (tagsToCheck > 0) add("tags", "attention", `Check the values of ${count(tagsToCheck, "tag")}`);
  if (openDeviations === null) {
    if (setup.events === 0 && setup.files_imported > 0) add("events", "todo", "Mark shutdowns and grade changes");
    if (setup.can_analyze) add("deviations", "todo", "Run the first analysis");
  } else if (openDeviations > 0) {
    add("deviations", "attention", `Review ${count(openDeviations, "deviation")}`);
  }
  return tasks;
}

export function nextStep(setup: Setup): Step {
  if (setup.files_imported === 0) return "import";
  return setup.can_analyze ? "deviations" : "tags";
}
