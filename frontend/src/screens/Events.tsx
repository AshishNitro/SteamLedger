import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import { useDeleteEvent, useEvents, useMeta, useRuns, useSaveEvent } from "../api/queries";
import type { Column, EventType, PlantEvent } from "../api/types";
import { formatDuration } from "../lib/format";
import { hoursIn } from "../lib/interval";
import { formatPlantRange, formatPlantTime, plantTimeInput } from "../lib/plantTime";
import { Dialog } from "../ui/Dialog";
import { Field } from "../ui/Field";
import { Loaded } from "../ui/Loaded";
import { Mark } from "../ui/Mark";
import { Problem } from "../ui/Problem";
import { ScreenTitle } from "../ui/ScreenTitle";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { useColumnContext } from "./ColumnLayout";
import styles from "./screens.module.css";

type Open = { action: "add" } | { action: "edit" | "delete"; event: PlantEvent } | null;

export function Events() {
  const column = useColumnContext();
  const meta = useMeta();
  const events = useEvents(column.id);
  const [open, setOpen] = useState<Open>(null);
  const lastAnalysis = useRuns(column.id).data?.find(({ kind, status }) => kind === "full" && status === "done");
  const close = () => setOpen(null);

  return (
    <>
      <ScreenTitle
        title="Events"
        intro="Mark the times when the column did not run normally. The app does not compare steam use inside these times, because the difference would look like a steam loss."
        actions={<button onClick={() => setOpen({ action: "add" })}>Add event</button>}
      />
      <Loaded query={meta} what="the event types">
        {({ event_types }) => (
          <>
            <Section title="Marked events" intro="After you change an event, run the analysis again.">
              <p role="status" className={styles.changed}>
                {lastAnalysis?.events_changed && (
                  <>
                    The last analysis does not include every change. <Link to="../deviations">Run the analysis again</Link>
                  </>
                )}
              </p>
              <Loaded query={events} what="the events">
                {(list) =>
                  list.length === 0 ? (
                    <div className={ui.empty}>
                      <p>
                        No events yet. Without shutdowns and grade changes, the app can flag normal operation by mistake.
                        Import an event file or add events here.
                      </p>
                    </div>
                  ) : (
                    <EventTable column={column} events={list} types={event_types} onOpen={setOpen} />
                  )
                }
              </Loaded>
            </Section>
            {(open?.action === "add" || open?.action === "edit") && (
              <EventDialog column={column} types={event_types} event={open.action === "edit" ? open.event : null}
                onClose={close} />
            )}
            {open?.action === "delete" && (
              <DeleteDialog column={column} types={event_types} event={open.event} onClose={close} />
            )}
          </>
        )}
      </Loaded>
    </>
  );
}

interface TableProps {
  column: Column;
  events: PlantEvent[];
  types: EventType[];
  onOpen: (open: Open) => void;
}

function EventTable({ column, events, types, onOpen }: TableProps) {
  const typeOf = new Map(types.map((type) => [type.id, type]));
  return (
    <div className={ui.scroll}>
      <table className={ui.cards}>
        <thead>
          <tr>
            <th>Type</th>
            <th>Start</th>
            <th>End</th>
            <th data-number>Length</th>
            <th>Description</th>
            <th>Source</th>
            <th>
              <span className="visually-hidden">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {events.map((event) => {
            const type = typeOf.get(event.type);
            return (
              <tr key={event.id}>
                <td>
                  <strong>
                    {type?.label}
                    {event.grade && ` to ${event.grade}`}
                  </strong>
                  {type && !type.excluded && <small className={styles.block}>Shown only, not excluded</small>}
                </td>
                <td data-time data-label="Start">{formatPlantTime(event.start, column.timezone, "minute")}</td>
                <td data-time data-label="End">{formatPlantTime(event.end, column.timezone, "minute")}</td>
                <td data-number data-label="Length">{formatDuration(hoursIn(event))}</td>
                <td data-label="Description">{event.description || "None"}</td>
                <td data-label="Source">{event.source === "file" ? "File" : "Added here"}</td>
                <td className={styles.rowActions}>
                  <button data-kind="quiet" onClick={() => onOpen({ action: "edit", event })}>
                    Edit
                  </button>
                  <button data-kind="quiet" onClick={() => onOpen({ action: "delete", event })}>
                    Delete
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

interface DialogProps {
  column: Column;
  types: EventType[];
  event: PlantEvent | null;
  onClose: () => void;
}

function EventDialog({ column, types, event, onClose }: DialogProps) {
  const save = useSaveEvent(column.id, event?.id ?? null);
  const [typeId, setTypeId] = useState<PlantEvent["type"]>(event?.type ?? "shutdown");
  const [start, setStart] = useState(event ? plantTimeInput(event.start, column.timezone) : "");
  const [end, setEnd] = useState(event ? plantTimeInput(event.end, column.timezone) : "");
  const [grade, setGrade] = useState(event?.grade ?? "");
  const [description, setDescription] = useState(event?.description ?? "");
  const type = types.find((candidate) => candidate.id === typeId);

  const submit = (submitted: FormEvent) => {
    submitted.preventDefault();
    save.mutate(
      { type: typeId, start_local: start, end_local: end, grade: typeId === "grade_change" ? grade : null, description },
      { onSuccess: onClose },
    );
  };

  return (
    <Dialog title={event ? "Edit event" : "Add event"} onClose={onClose}>
      <form className={ui.form} onSubmit={submit}>
        <Field label="Type" hint={type?.help}>
          {(ids) => (
            <select
              {...ids}
              value={typeId}
              onChange={(e) => {
                const chosen = types.find((candidate) => candidate.id === e.target.value);
                if (chosen) setTypeId(chosen.id);
              }}
            >
              {types.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <div className={ui.formRow}>
          <Field label="Start" hint={`Plant time, ${column.timezone}`}>
            {(ids) => <input {...ids} type="datetime-local" required value={start} onChange={(e) => setStart(e.target.value)} />}
          </Field>
          <Field label="End">
            {(ids) => (
              <input {...ids} type="datetime-local" required min={start} value={end} onChange={(e) => setEnd(e.target.value)} />
            )}
          </Field>
        </div>
        <TimeCheck column={column} start={start} end={end} />
        {typeId === "grade_change" && (
          <Field
            label="New grade"
            hint={
              column.grades.length > 1
                ? "The time between start and end is the transition. The app does not compare it. After the end, the new grade applies."
                : "This column has only one grade. Add the new grade in the column settings first."
            }
          >
            {(ids) => (
              <select {...ids} required value={grade} onChange={(e) => setGrade(e.target.value)}>
                <option value="">Choose a grade</option>
                {column.grades.map(({ name }) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            )}
          </Field>
        )}
        <Field label="Description (optional)">
          {(ids) => (
            <input {...ids} maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
          )}
        </Field>
        {save.error && <Problem title="The event was not saved." error={save.error} />}
        <div className={ui.formEnd}>
          <button type="submit" data-kind="primary" disabled={save.isPending}>
            {event ? "Save event" : "Add event"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/** Repeats the times in words, because the browser can show day and month in another order than the plant uses. */
function TimeCheck({ column, start, end }: { column: Column; start: string; end: string }) {
  if (!start || !end) return null;
  const zone = column.timezone;
  // These are wall-clock times of the plant. Read and written as UTC, they stay as the user entered them.
  const times = { start: `${start}Z`, end: `${end}Z` };
  const hours = hoursIn(times);
  const { data_start, data_end } = column;
  const isOutside =
    data_start && data_end && (end <= plantTimeInput(data_start, zone) || start >= plantTimeInput(data_end, zone));

  const warning =
    hours <= 0
      ? "The end must be later than the start."
      : isOutside &&
        `This event is outside the imported data (${formatPlantTime(data_start, zone, "day")} to ` +
          `${formatPlantTime(data_end, zone, "day")}). Check the year and the month.`;
  return (
    <div role="status">
      {hours > 0 && (
        <p>
          {formatDuration(hours)}, {formatPlantRange(times.start, times.end, "UTC")}.
        </p>
      )}
      {warning && (
        <p className={styles.caution}>
          <Mark kind="attention" />
          {warning}
        </p>
      )}
    </div>
  );
}

function effectOfDeletion(event: PlantEvent, isExcluded: boolean, zone: string): string {
  if (!isExcluded) return "The event goes away from the charts. Results do not change.";
  const range = formatPlantRange(event.start, event.end, zone);
  const effect = `The next analysis will use the data from ${range} as normal operation.`;
  return event.grade ? `${effect} The app will also assume that the grade did not change to ${event.grade}.` : effect;
}

function DeleteDialog({ column, types, event, onClose }: DialogProps & { event: PlantEvent }) {
  const remove = useDeleteEvent(column.id);
  const isExcluded = types.find((type) => type.id === event.type)?.excluded ?? true;
  return (
    <Dialog title="Delete this event?" onClose={onClose}>
      <div className={ui.form}>
        <p>{effectOfDeletion(event, isExcluded, column.timezone)}</p>
        {remove.error && <Problem title="The event was not deleted." error={remove.error} />}
        <div className={ui.formEnd}>
          <button data-kind="primary" disabled={remove.isPending} onClick={() => remove.mutate(event.id, { onSuccess: onClose })}>
            Delete event
          </button>
          <button onClick={onClose}>Keep event</button>
        </div>
      </div>
    </Dialog>
  );
}
