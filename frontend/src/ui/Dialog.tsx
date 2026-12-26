import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import type { BlockerFunction } from "react-router";
import { LeaveGuard } from "./LeaveGuard";
import { Problem } from "./Problem";
import styles from "./ui.module.css";

interface Props {
  title: string;
  /** Without it, the user cannot close the dialog. */
  onClose?: () => void;
  children: ReactNode;
}

// The page behind the dialog cannot be used, so only the Back and Forward buttons of the browser lead away.
const byBrowserButton: BlockerFunction = ({ historyAction }) => historyAction === "POP";

/** A dialog with input that is not saved asks before it closes. */
export function Dialog({ title, onClose, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [edited, setEdited] = useState(false);
  const [asking, setAsking] = useState(false);

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    // The browser would start at the Close button.
    dialog?.querySelector<HTMLElement>("form input, form select")?.focus();
    return () => dialog?.close();
  }, []);

  const close = () => {
    if (edited) setAsking(true);
    else onClose?.();
  };
  // On a second Escape the browser closes the dialog without a cancel event.
  const closedByBrowser = () => {
    if (!ref.current || ref.current.open) return;
    ref.current.showModal();
    close();
  };

  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      aria-labelledby={titleId}
      onInput={() => setEdited(true)}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      onClose={closedByBrowser}
    >
      <header>
        <h2 id={titleId}>{title}</h2>
        {onClose && (
          <button type="button" data-kind="quiet" onClick={close}>
            Close
          </button>
        )}
      </header>
      {asking && onClose && <NotSaved onKeep={() => setAsking(false)} onDiscard={onClose} />}
      {edited && onClose && (
        <LeaveGuard blocks={byBrowserButton}>
          {({ stay, leave }) => {
            // The page before this one can also show the dialog, so it has to close too.
            const discard = () => {
              leave();
              onClose();
            };
            return <NotSaved onKeep={stay} onDiscard={discard} />;
          }}
        </LeaveGuard>
      )}
      {children}
    </dialog>
  );
}

function NotSaved({ onKeep, onDiscard }: { onKeep: () => void; onDiscard: () => void }) {
  return (
    <div className={styles.asking}>
      <Problem title="Your input is not saved.">
        <button type="button" autoFocus onClick={onKeep}>
          Keep editing
        </button>
        <button type="button" onClick={onDiscard}>
          Discard input
        </button>
      </Problem>
    </div>
  );
}
