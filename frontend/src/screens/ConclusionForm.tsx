import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import { useDeviations, useSaveReview } from "../api/queries";
import type { Conclusion, DeviationDetail } from "../api/types";
import { byLevel, conclusionNames, isOpen } from "../lib/deviations";
import { formatPlantTime } from "../lib/plantTime";
import { Field } from "../ui/Field";
import { LeaveWarning } from "../ui/LeaveWarning";
import { Problem } from "../ui/Problem";
import ui from "../ui/ui.module.css";
import styles from "./results.module.css";

const choices: { id: Conclusion; help: string }[] = [
  { id: "useful", help: "A real difference that needs follow-up." },
  { id: "known", help: "The plant already knew about it." },
  { id: "false", help: "Operation was normal. The next analysis can use this time for comparison, so be sure." },
  { id: "unclear", help: "The data does not support a conclusion." },
];

export function ConclusionForm({ deviation }: { deviation: DeviationDetail }) {
  const { review, column } = deviation;
  const save = useSaveReview(deviation.id, deviation.run_id, column.id);
  const [conclusion, setConclusion] = useState<Conclusion | null>(review?.conclusion ?? null);
  const [comment, setComment] = useState(review?.comment ?? "");
  const [minutes, setMinutes] = useState(review?.minutes_spent?.toString() ?? "");

  const entered = { comment: comment.trim(), minutes_spent: minutes === "" ? null : Number(minutes) };
  const isSaved =
    conclusion === (review?.conclusion ?? null) &&
    entered.comment === (review?.comment.trim() ?? "") &&
    entered.minutes_spent === (review?.minutes_spent ?? null);
  const savedBy =
    review && `Saved by ${review.reviewed_by} on ${formatPlantTime(review.reviewed_at, column.timezone, "minute")}.`;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (conclusion) save.mutate({ conclusion, ...entered });
  };

  return (
    <form className={ui.form} onSubmit={submit}>
      <LeaveWarning unsaved={!isSaved} text="Your conclusion for this deviation is not saved." />
      <fieldset className={styles.choices}>
        <legend className="visually-hidden">Conclusion</legend>
        {choices.map(({ id, help }) => (
          <label key={id}>
            <input type="radio" name="conclusion" required checked={conclusion === id} onChange={() => setConclusion(id)} />
            <span>
              <strong>{conclusionNames[id]}</strong> {help}
            </span>
          </label>
        ))}
      </fieldset>
      <Field label="Comment" hint="What did you check, and what did you find?">
        {(ids) => <textarea {...ids} maxLength={4000} value={comment} onChange={(event) => setComment(event.target.value)} />}
      </Field>
      <Field label="Minutes you spent (optional)">
        {(ids) => (
          <input {...ids} type="number" min="0" max="10000" value={minutes}
            onChange={(event) => setMinutes(event.target.value)} />
        )}
      </Field>
      {save.error && <Problem title="The conclusion was not saved." error={save.error} />}
      <div className={ui.formEnd}>
        <button type="submit" data-kind={review && isSaved ? undefined : "primary"} disabled={save.isPending}>
          Save conclusion
        </button>
        <span className={ui.note} role="status">
          {review?.carried_over && "Carried over from an earlier run. "}
          {savedBy}
          {review && !isSaved && " Your changes are not saved."}
        </span>
      </div>
      {review && isSaved && <NextItem deviation={deviation} />}
    </form>
  );
}

function NextItem({ deviation }: { deviation: DeviationDetail }) {
  const { data } = useDeviations(deviation.run_id);
  if (!data) return null;
  const open = byLevel(data).investigate.filter((item) => isOpen(item) && item.id !== deviation.id);
  const [next] = open;
  return next ? (
    <p className={ui.formEnd}>
      <Link className={`button ${styles.nextStep}`} to={`../deviations/${next.id}`}>
        Go to the next open item
      </Link>
      <span className={ui.note}>{open.length} still to review</span>
    </p>
  ) : (
    <p>
      Every item to investigate has a conclusion. <Link to="../deviations">Back to all deviations</Link>
    </p>
  );
}
