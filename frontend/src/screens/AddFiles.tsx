import { type DragEvent, useState } from "react";
import { type NewFile, useMeta, useUpload } from "../api/queries";
import type { Column, DateOrder, FileKind, PlantFile } from "../api/types";
import { count } from "../lib/format";
import { exampleCsv, exampleRows, guessKind, kindIds } from "../lib/plantFiles";
import { Field } from "../ui/Field";
import { Mark } from "../ui/Mark";
import { Problem } from "../ui/Problem";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { dateOrders, kindTexts } from "./fileKinds";
import styles from "./Import.module.css";

/** Enough for the title lines and the header of an export. */
const HEADER_BYTES = 4000;
const PREVIEW_COLUMNS = 5;

const nameOf = (kind: FileKind) => kindTexts[kind].label.toLowerCase();

/** Files that wait for an answer, because their header does not fit the chosen type. Each has the type that fits. */
interface Question {
  files: NewFile[];
  chosen: FileKind;
}

export function AddFiles({ column, files }: { column: Column; files: PlantFile[] }) {
  const meta = useMeta();
  const upload = useUpload(column.id);
  const importedOf = (kind: FileKind) => files.filter((file) => file.kind === kind && file.status === "imported").length;
  const [kind, setKind] = useState<FileKind>(() => kindIds.find((id) => importedOf(id) === 0) ?? "historian");
  const [dateOrder, setDateOrder] = useState<DateOrder>("auto");
  const [tooLarge, setTooLarge] = useState<string[]>([]);
  const [question, setQuestion] = useState<Question | null>(null);

  const limitMb = meta.data?.max_upload_mb;
  const repeated = upload.data?.filter((file) => file.already_uploaded) ?? [];

  const send = (newFiles: NewFile[]) => {
    setQuestion(null);
    upload.mutate({ files: newFiles, dateOrder });
  };
  const takeFiles = async (chosen: File[]) => {
    const isTooLarge = (file: File) => limitMb !== undefined && file.size > limitMb * 1_000_000;
    setTooLarge(chosen.filter(isTooLarge).map((file) => file.name));
    const allowed = chosen.filter((file) => !isTooLarge(file));
    if (allowed.length === 0) return;
    const newFiles = await Promise.all(
      allowed.map(async (content) => ({ content, kind: guessKind(await content.slice(0, HEADER_BYTES).text()) ?? kind })),
    );
    if (newFiles.every((file) => file.kind === kind)) send(newFiles);
    else setQuestion({ files: newFiles, chosen: kind });
  };

  return (
    <Section title="Add files">
      <div className={styles.add}>
        <fieldset className={styles.kinds}>
          <legend>What is in the file?</legend>
          {kindIds.map((id) => (
            <label key={id}>
              <input type="radio" name="kind" checked={kind === id} onChange={() => setKind(id)} />
              <span>
                <strong>{kindTexts[id].label}</strong>
                <KindState required={kindTexts[id].required} imported={importedOf(id)} />
                <span>{kindTexts[id].help}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <div className={ui.form}>
          <FileFormat kind={kind} grades={column.grades.map((grade) => grade.name)} />
          {kind !== "tag_list" && (
            <Field label="Date order in the file" hint={`The app reads times without a zone as ${column.timezone}.`}>
              {(ids) => (
                <select
                  {...ids}
                  value={dateOrder}
                  onChange={(event) => {
                    const chosen = dateOrders.find((order) => order.id === event.target.value);
                    if (chosen) setDateOrder(chosen.id);
                  }}
                >
                  {dateOrders.map((order) => (
                    <option key={order.id} value={order.id}>
                      {order.label}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          )}
          <DropArea kind={kind} limitMb={limitMb} isUploading={upload.isPending} onFiles={(chosen) => void takeFiles(chosen)} />
          <div aria-live="polite" className={ui.form}>
            {question && <KindQuestion {...question} onAnswer={send} />}
            {upload.error && <Problem title="The upload stopped." error={upload.error} />}
            {tooLarge.length > 0 && (
              <Problem title="Not uploaded." error={new Error(`Larger than ${limitMb} MB: ${tooLarge.join(", ")}.`)} />
            )}
            {repeated.map((file) => (
              <p key={file.id} className={styles.repeated}>
                <Mark kind="done" />
                <span>{file.name} is already here. Nothing was added.</span>
              </p>
            ))}
          </div>
        </div>
      </div>
    </Section>
  );
}

function KindState({ required, imported }: { required: boolean; imported: number }) {
  if (imported === 0) return <small>{required ? "Required" : "Recommended"}</small>;
  return (
    <small>
      <Mark kind="done" />
      {count(imported, "file")} imported
    </small>
  );
}

function FileFormat({ kind, grades }: { kind: FileKind; grades: string[] }) {
  const [header = [], ...rows] = exampleRows(kind, grades).map((row) =>
    row.length > PREVIEW_COLUMNS ? [...row.slice(0, PREVIEW_COLUMNS), "…"] : row,
  );
  return (
    <div className={styles.format}>
      <h3>How the file can look</h3>
      <div className={ui.scroll}>
        <table>
          <thead>
            <tr>
              {header.map((name) => (
                <th key={name}>{name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 2).map((row) => (
              <tr key={row.join()}>
                {row.map((cell, index) => (
                  <td key={header[index]}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className={ui.note}>{kindTexts[kind].format}</p>
      <a
        download={`example_${kind}.csv`}
        href={`data:text/csv;charset=utf-8,${encodeURIComponent(exampleCsv(kind, grades))}`}
      >
        Download an example
      </a>
    </div>
  );
}

interface DropAreaProps {
  kind: FileKind;
  limitMb: number | undefined;
  isUploading: boolean;
  onFiles: (files: File[]) => void;
}

function DropArea({ kind, limitMb, isUploading, onFiles }: DropAreaProps) {
  const [dragging, setDragging] = useState(false);
  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragging(false);
    if (!isUploading) onFiles([...event.dataTransfer.files]);
  };
  return (
    <label
      className={styles.drop}
      data-dragging={dragging}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={drop}
    >
      <input
        type="file"
        multiple
        accept=".csv,.txt,.xlsx"
        disabled={isUploading}
        onChange={(event) => {
          onFiles([...(event.target.files ?? [])]);
          event.target.value = "";
        }}
      />
      <strong>{isUploading ? "Uploading…" : `Drop ${nameOf(kind)} here, or choose files`}</strong>
      <span>CSV or Excel (.xlsx){limitMb !== undefined && `, up to ${limitMb} MB each`}</span>
    </label>
  );
}

function KindQuestion({ files, chosen, onAnswer }: Question & { onAnswer: (files: NewFile[]) => void }) {
  const others = files.filter((file) => file.kind !== chosen);
  const guessed = [...new Set(others.map((file) => nameOf(file.kind)))].join(" and ");
  const names = others.map((file) => file.content.name).join(", ");
  return (
    <Problem title={`${names} ${others.length === 1 ? "looks" : "look"} like ${guessed}, not ${nameOf(chosen)}.`}>
      <button type="button" data-kind="primary" onClick={() => onAnswer(files)}>
        Upload as {guessed}
      </button>
      <button type="button" onClick={() => onAnswer(files.map(({ content }) => ({ content, kind: chosen })))}>
        Upload as {nameOf(chosen)}
      </button>
    </Problem>
  );
}
