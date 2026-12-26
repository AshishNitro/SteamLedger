import { count, formatDuration } from "../lib/format";
import { hoursIn } from "../lib/interval";
import { formatPlantRange } from "../lib/plantTime";
import styles from "./results.module.css";

interface LabelledTime {
  label: string;
  start: string;
  end: string;
  note?: string;
}

/** Times with a reason, grouped by the reason, longest first. */
export function TimeList({ times, zone }: { times: LabelledTime[]; zone: string }) {
  const groups = [...Map.groupBy(times, ({ label }) => label)]
    .map(([label, members]) => ({ label, members, hours: members.reduce((sum, member) => sum + hoursIn(member), 0) }))
    .sort((a, b) => b.hours - a.hours);
  return (
    <ul className={styles.times}>
      {groups.map(({ label, members, hours }) => (
        <li key={label}>
          <details>
            <summary>
              <strong>{label}</strong> <span>{`${count(members.length, "time")}, ${formatDuration(hours)}`}</span>
            </summary>
            <ul>
              {members.map(({ start, end, note }) => (
                <li key={start}>
                  {formatPlantRange(start, end, zone)} ({formatDuration(hoursIn({ start, end }))}){note && `. ${note}`}
                </li>
              ))}
            </ul>
          </details>
        </li>
      ))}
    </ul>
  );
}
