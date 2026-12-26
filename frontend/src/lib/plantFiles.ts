import type { FileKind } from "../api/types";

/** Small files that the importer accepts. Together they are enough to map every required tag. */
const examples: Record<FileKind, string[][]> = {
  historian: [
    ["timestamp", "FI-101", "FI-102", "FI-103", "FI-105", "PI-101", "TI-101", "TI-102"],
    ["2026-05-01 00:00", "10050", "4020", "6030", "4.82", "1.13", "67.4", "102.8"],
    ["2026-05-01 00:05", "10080", "4035", "6045", "4.84", "1.13", "67.4", "102.9"],
    ["2026-05-01 00:10", "10020", "4010", "6015", "4.81", "1.12", "67.3", "102.8"],
  ],
  lab: [
    ["sample_time", "result_time", "test", "value", "unit"],
    ["2026-05-01 06:00", "2026-05-01 07:10", "Distillate purity", "99.62", "wt%"],
    ["2026-05-01 06:00", "2026-05-01 07:10", "Feed composition", "40.1", "wt%"],
    ["2026-05-01 14:00", "2026-05-01 15:05", "Distillate purity", "99.58", "wt%"],
  ],
  events: [
    ["type", "start", "end", "grade", "description"],
    ["shutdown", "2026-05-02 06:00", "2026-05-02 18:00", "", "Planned inspection"],
    ["grade_change", "2026-05-03 08:00", "2026-05-03 14:00", "GRADE", "New campaign"],
    ["calibration", "2026-05-04 09:00", "2026-05-04 11:00", "", "Steam meter check"],
  ],
  tag_list: [
    ["tag", "description", "unit"],
    ["FI-101", "Feed flow", "kg/h"],
    ["FI-102", "Distillate flow", "kg/h"],
    ["FI-103", "Bottoms flow", "kg/h"],
    ["FI-105", "Reboiler steam flow", "t/h"],
    ["PI-101", "Column top pressure", "bara"],
    ["TI-101", "Column top temperature", "degC"],
    ["TI-102", "Column bottom temperature", "degC"],
  ],
};

export const kindIds = ["historian", "lab", "events", "tag_list"] as const satisfies FileKind[];

/** The importer refuses a grade that the column does not have, so the example needs the names of its grades. */
export function exampleRows(kind: FileKind, grades: string[]): string[][] {
  const newGrade = grades[1] ?? grades[0] ?? "";
  return examples[kind].map((row) => row.map((cell) => (cell === "GRADE" ? newGrade : cell)));
}

export function exampleCsv(kind: FileKind, grades: string[]): string {
  const quoted = (cell: string) => (/[",\n]/.test(cell) ? `"${cell.replaceAll('"', '""')}"` : cell);
  return exampleRows(kind, grades).map((row) => `${row.map(quoted).join(",")}\r\n`).join("");
}

/** Header names without units, spaces, and case, in the way the importer compares them. */
const plain = (header: string) => header.replace(/[([].*?[)\]]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");

/** Finds the type of a text file from the names in its header. Null when they do not show it. */
export function guessKind(start: string): FileKind | null {
  for (const line of start.split(/\r\n|\r|\n/)) {
    const names = new Set(line.split(/[,;\t]/).map(plain));
    const has = (...options: string[]) => options.some((name) => names.has(name));
    const isLab = has("test", "testname", "analysis", "parameter");
    if (has("sampletime", "sampletimestamp", "sampledat", "sampledatetime")) return isLab ? "lab" : null;
    if (isLab) return null;
    if (has("start", "starttime", "begin") && has("end", "endtime", "stop")) return "events";
    if (has("timestamp", "datetime", "dateandtime", "localtime", "date", "time")) return "historian";
    if (has("tag", "tagname", "tagid", "pointname") && has("description", "descriptor", "unit", "units", "engunits")) {
      return "tag_list";
    }
  }
  return null;
}
