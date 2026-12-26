import { type ReactNode, useEffect } from "react";
import styles from "./ui.module.css";

interface Props {
  title: string;
  intro: string;
  actions?: ReactNode;
}

export function ScreenTitle({ title, intro, actions }: Props) {
  useEffect(() => {
    document.title = `${title} | Columnwise`;
  }, [title]);
  return (
    <header className={styles.screenTitle}>
      <div>
        <h1>{title}</h1>
        <p>{intro}</p>
      </div>
      {actions && <div className={styles.actions}>{actions}</div>}
    </header>
  );
}
