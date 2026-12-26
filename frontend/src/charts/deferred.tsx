import { type ComponentType, type ReactNode, useEffect, useState } from "react";
import styles from "./charts.module.css";

interface DeferredChart<Props> {
  (props: Props): ReactNode;
  /** Starts the download. A screen calls it when its numbers are visible, also when the chart has no data yet. */
  preload: () => void;
}

/**
 * A chart that loads after its screen. The chart library is the largest part of the app, and a slow computer needs a
 * moment to start it, so the numbers and the lists come first. The height keeps the place free.
 * This is not React.lazy, because React holds back a new Suspense result for 300 ms.
 */
export function deferred<Props extends object>(load: () => Promise<ComponentType<Props>>, height: number): DeferredChart<Props> {
  let request: Promise<void> | undefined;
  let Chart: ComponentType<Props> | undefined;
  let hasFailed = false;

  const start = () =>
    (request ??= load().then(
      (loaded) => {
        Chart = loaded;
      },
      () => {
        hasFailed = true;
      },
    ));

  function Deferred(props: Props) {
    const [, setSettled] = useState(false);
    useEffect(() => {
      let isMounted = true;
      if (!Chart) void start().then(() => isMounted && setSettled(true));
      return () => {
        isMounted = false;
      };
    }, []);
    if (Chart) return <Chart {...props} />;
    return (
      <p role="status" className={styles.loading} style={{ minHeight: height }}>
        {hasFailed ? "The chart did not load. Reload the page to try again." : "Loading the chart…"}
      </p>
    );
  }
  Deferred.preload = () => void start();
  return Deferred;
}
