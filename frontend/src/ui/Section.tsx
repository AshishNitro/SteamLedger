import { type ReactNode, useId } from "react";
import styles from "./ui.module.css";

interface Props {
  title: string;
  intro?: string;
  actions?: ReactNode;
  children: ReactNode;
}

export function Section({ title, intro, actions, children }: Props) {
  const id = useId();
  return (
    <section className={styles.section} aria-labelledby={id}>
      <header>
        <div>
          <h2 id={id}>{title}</h2>
          {intro && <p>{intro}</p>}
        </div>
        {actions}
      </header>
      {children}
    </section>
  );
}
