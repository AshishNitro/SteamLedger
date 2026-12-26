import type { DateOrder, FileKind } from "../api/types";

interface KindText {
  label: string;
  required: boolean;
  help: string;
  /** What the importer needs. The names come from backend/app/importer. */
  format: string;
}

export const kindTexts: Record<FileKind, KindText> = {
  historian: {
    label: "Historian data",
    required: true,
    help: "Sensor readings over time.",
    format:
      "One time column, then one column for each tag. A file with the three columns tag, time, and value also works. " +
      "The units come from the tag list, or you choose them later.",
  },
  lab: {
    label: "Laboratory results",
    required: true,
    help: "Product purity, with the time when each sample was taken.",
    format:
      "Required columns: sample_time, test, and value. Optional: result_time and unit. " +
      "The sample time is when the sample was taken, not when the result was ready.",
  },
  events: {
    label: "Events",
    required: false,
    help: "Shutdowns, grade changes, and calibrations. You can also add them by hand on the Events screen.",
    format:
      "Required columns: type, start, and end. A grade change also needs the new grade, with the same name as in the column " +
      "settings. Types: shutdown, grade_change, calibration, quality_override, maintenance.",
  },
  tag_list: {
    label: "Tag list",
    required: false,
    help: "Description and unit of each tag. With it, the app can suggest what each tag measures.",
    format: "Required column: tag. The suggestions also need description and unit.",
  },
};

export const dateOrders: { id: DateOrder; label: string }[] = [
  { id: "auto", label: "Find it from the file" },
  { id: "day_first", label: "Day first (31/12/2026)" },
  { id: "month_first", label: "Month first (12/31/2026)" },
];
