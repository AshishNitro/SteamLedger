import type { ImportReport } from "../api/types";
import { count, formatShare } from "./format";
import type { StepState } from "./setup";

/** A few bad values and times are normal in an export. More than this share points to a problem with the file. */
const NORMAL_SHARE = { text: 0.05, times: 0.01 };

const shareOf = (part: number, all: number) => (all > 0 ? part / all : 0);

/** Says how much of a file the app used, and if the engineer should do something about it. */
export function judgeImport(report: ImportReport): Pick<StepState, "state"> & { text: string } {
  const values = report.values_imported + report.values_already_present + report.not_numeric;
  const texts = shareOf(report.not_numeric, values);
  const lostTimes = shareOf(report.rejected_times, report.rows_read);
  const sentences: string[] = [];

  if (texts > NORMAL_SHARE.text) {
    sentences.push(`${formatShare(texts)} of the values are text. They became gaps. Check the export.`);
  } else if (texts > 0) {
    sentences.push(`${formatShare(texts)} of the values are text, for example Bad. They became gaps. This is normal.`);
  }
  if (lostTimes > 0) {
    sentences.push(`${formatShare(lostTimes)} of the rows have no usable time, so the app did not use them.`);
  }
  if (report.conflicting_values > 0) {
    sentences.push(
      `${count(report.conflicting_values, "value differs", "values differ")} from an earlier value for the same time. ` +
        "The app kept the earlier ones.",
    );
  }

  const needsCheck = texts > NORMAL_SHARE.text || lostTimes > NORMAL_SHARE.times || report.conflicting_values > 0;
  const nothingLost = report.notes.length > 0 ? "The app used the file. Read the notes." : "The app used the complete file.";
  return { state: needsCheck ? "attention" : "done", text: sentences.join(" ") || nothingLost };
}
