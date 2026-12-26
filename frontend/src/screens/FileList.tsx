import { useEffect, useId, useState } from "react";
import { useLocation } from "react-router";
import { isBusy, useDeleteFile, useReplaceFile } from "../api/queries";
import type { Column, FileKind, ImportReport, PlantFile } from "../api/types";
import { count, formatBytes, formatDuration } from "../lib/format";
import { judgeImport } from "../lib/importReport";
import { formatPlantRange, formatPlantTime } from "../lib/plantTime";
import { failedFile, type StepState } from "../lib/setup";
import { Dialog } from "../ui/Dialog";
import { Mark } from "../ui/Mark";
import { Problem } from "../ui/Problem";
import ui from "../ui/ui.module.css";
import { dateOrders, kindTexts } from "./fileKinds";
import styles from "./Import.module.css";

type Status = { mark: StepState["state"]; label: string };

const statuses: Record<PlantFile["status"], Status> = {
  queued: { mark: "busy", label: "Waiting" },
  importing: { mark: "busy", label: "Importing" },
  imported: { mark: "done", label: "Imported" },
  failed: { mark: "attention", label: "Failed" },
  deleting: { mark: "busy", label: "Deleting" },
};
const deletionStopped: Status = { mark: "attention", label: "Not deleted" };

const contentOf: Record<FileKind, string> = { historian: "value", lab: "result", events: "event", tag_list: "tag" };

export function FileList({ column, files }: { column: Column; files: PlantFile[] }) {
  const [toDelete, setToDelete] = useState<PlantFile | null>(null);
  const firstFailed = files.find(({ status }) => status === "failed");

  // The browser cannot go to this place itself, because the files load after the page.
  const { hash, key } = useLocation();
  useEffect(() => {
    if (hash === `#${failedFile}`) document.getElementById(failedFile)?.scrollIntoView();
  }, [hash, key]);

  return (
    <>
      <ul className={styles.files}>
        {files.map((file) => (
          <FileRow key={file.id} place={file === firstFailed ? failedFile : undefined} file={file} column={column}
            onDelete={() => setToDelete(file)} />
        ))}
      </ul>
      {toDelete && <DeleteDialog column={column} file={toDelete} onClose={() => setToDelete(null)} />}
    </>
  );
}

function DeleteDialog({ column, file, onClose }: { column: Column; file: PlantFile; onClose: () => void }) {
  const remove = useDeleteFile(column.id);
  return (
    <Dialog title="Delete this file?" onClose={onClose}>
      <div className={ui.form}>
        <p>
          The app removes {file.name} and every value that came from it. Values that another file also contains stay.
          Earlier analyses keep their results.
        </p>
        {remove.error && <Problem title="The file was not deleted." error={remove.error} />}
        <div className={ui.formEnd}>
          <button data-kind="primary" disabled={remove.isPending} onClick={() => remove.mutate(file.id, { onSuccess: onClose })}>
            Delete file
          </button>
          <button onClick={onClose}>Keep file</button>
        </div>
      </div>
    </Dialog>
  );
}

interface RowProps {
  file: PlantFile;
  column: Column;
  /** The id that an address can lead to. */
  place: string | undefined;
  onDelete: () => void;
}

function FileRow({ file, column, place, onDelete }: RowProps) {
  const nameId = useId();
  const isDeletion = file.status === "deleting";
  const status = isDeletion && file.error ? deletionStopped : statuses[file.status];
  return (
    <li id={place}>
      <div className={styles.fileHead}>
        <span className={styles.fileStatus}>
          <Mark kind={status.mark} />
          {status.label}
        </span>
        <span className={styles.fileName}>
          <strong id={nameId}>{file.name}</strong>
          <small>
            {kindTexts[file.kind].label}, {formatBytes(file.size_bytes)}, uploaded by {file.uploaded_by} on{" "}
            {formatPlantTime(file.uploaded_at, column.timezone, "minute")}
          </small>
        </span>
        <span className={styles.fileActions}>
          {!isDeletion && (
            <a href={`/api/files/${file.id}/original`} aria-describedby={nameId} download>
              Download
            </a>
          )}
          {!isBusy(file) && (
            <button data-kind="quiet" aria-describedby={nameId} onClick={onDelete}>
              Delete
            </button>
          )}
        </span>
      </div>
      {file.error && isDeletion && <Problem title="This file was not deleted." error={new Error(file.error)} />}
      {file.error && !isDeletion && <FailedImport column={column} file={file} reason={file.error} />}
      {file.report && <Report report={file.report} kind={file.kind} zone={column.timezone} />}
    </li>
  );
}

/** Offers the correction where the problem is shown. The new file takes the place of the failed one. */
function FailedImport({ column, file, reason }: { column: Column; file: PlantFile; reason: string }) {
  const replace = useReplaceFile(column.id);
  const isAboutDates = /date order/i.test(reason);
  return (
    <>
      <Problem title="This file was not imported." error={new Error(reason)}>
        {isAboutDates &&
          dateOrders
            .filter(({ id }) => id !== "auto" && id !== file.date_order)
            .map(({ id, label }) => (
              <button key={id} disabled={replace.isPending} onClick={() => replace.mutate({ failed: file, dateOrder: id })}>
                Import again, {label.toLowerCase()}
              </button>
            ))}
        <label className={`button ${styles.corrected}`}>
          <input
            type="file"
            accept=".csv,.txt,.xlsx"
            disabled={replace.isPending}
            onChange={(event) => {
              const corrected = event.target.files?.[0];
              if (corrected) replace.mutate({ failed: file, corrected, dateOrder: file.date_order });
              event.target.value = "";
            }}
          />
          Upload corrected file
        </label>
      </Problem>
      {replace.error && <Problem title="The file was not replaced." error={replace.error} />}
    </>
  );
}

function Report({ report, kind, zone }: { report: ImportReport; kind: FileKind; zone: string }) {
  const { state, text } = judgeImport(report);
  const range = report.start && report.end && `, ${formatPlantRange(report.start, report.end, zone)}`;
  const tags = kind === "historian" && report.tags.length > 0 && ` for ${count(report.tags.length, "tag")}`;
  const losses: [label: string, explanation: string, amount: number][] = [
    ["Text instead of a number", "Became a gap. The app never fills a gap.", report.not_numeric],
    ["Rows without a usable time", "Not used.", report.rejected_times],
    ["Same time, different value", "The app kept the earlier value.", report.conflicting_values],
    ["Repeated rows", "Used once.", report.duplicate_rows],
    ["Already here from another file", "Not added again.", report.values_already_present],
  ];
  return (
    <div className={styles.report}>
      <p>
        {count(report.values_imported, contentOf[kind])} added{tags}
        {range}.
      </p>
      <p className={styles.verdict}>
        <Mark kind={state} />
        {text}
      </p>
      {report.notes.length > 0 && (
        <ul className={styles.notes}>
          {report.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      <details>
        <summary>Import report</summary>
        <dl>
          <div>
            <dt>Rows read</dt>
            <dd>{report.rows_read.toLocaleString("en-GB")}</dd>
          </div>
          {report.interval_seconds !== null && (
            <div>
              <dt>Time between readings</dt>
              <dd>{formatDuration(report.interval_seconds / 3600)}</dd>
            </div>
          )}
          {losses.map(([label, explanation, amount]) => (
            <div key={label}>
              <dt>
                {label}
                <small>{explanation}</small>
              </dt>
              <dd>{amount.toLocaleString("en-GB")}</dd>
            </div>
          ))}
        </dl>
        {report.tags.length > 0 && <p className={ui.note}>Tags: {report.tags.join(", ")}</p>}
      </details>
    </div>
  );
}
