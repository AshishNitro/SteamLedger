import { Link, useRouteError } from "react-router";
import { Problem } from "../ui/Problem";
import { ScreenTitle } from "../ui/ScreenTitle";
import styles from "./screens.module.css";

export function NotFound() {
  return (
    <main className={styles.page}>
      <ScreenTitle title="This page does not exist" intro="The address may be wrong, or the page has moved." />
      <p>
        <Link to="/">Go to your columns</Link>
      </p>
    </main>
  );
}

export function ScreenError() {
  const error = useRouteError();
  return (
    <main className={styles.page}>
      <Problem
        title="This screen stopped working."
        error={error instanceof Error ? error : new Error("The app met an unexpected problem.")}
        onRetry={() => window.location.reload()}
      />
      <p>
        <Link to="/">Go to your columns</Link>
      </p>
    </main>
  );
}
