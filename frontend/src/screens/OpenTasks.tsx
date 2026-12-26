import { Link } from "react-router";
import type { OpenTask } from "../lib/setup";
import { Mark } from "../ui/Mark";
import styles from "./screens.module.css";

/** What the user still has to do for one column. Each entry leads to its screen. */
export function OpenTasks({ tasks, columnPath }: { tasks: OpenTask[]; columnPath: string }) {
  return (
    <ul className={styles.tasks}>
      {tasks.map(({ step, state, text, place }) => (
        <li key={text} className={styles.withMark}>
          <Mark kind={state} />
          <Link to={`${columnPath}/${step}${place}`}>{text}</Link>
        </li>
      ))}
    </ul>
  );
}
