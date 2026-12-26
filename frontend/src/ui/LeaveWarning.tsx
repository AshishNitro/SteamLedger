import type { BlockerFunction } from "react-router";
import { Dialog } from "./Dialog";
import { LeaveGuard } from "./LeaveGuard";
import ui from "./ui.module.css";

const toAnotherPage: BlockerFunction = ({ currentLocation, nextLocation }) => currentLocation.pathname !== nextLocation.pathname;

/** Asks before the user leaves a page with input that is not saved. It can be inside the form, so its buttons do not submit. */
export function LeaveWarning({ unsaved, text }: { unsaved: boolean; text: string }) {
  if (!unsaved) return null;
  return (
    <LeaveGuard blocks={toAnotherPage}>
      {({ stay, leave }) => (
        <Dialog title="Leave without saving?" onClose={stay}>
          <div className={ui.form}>
            <p>{text}</p>
            <div className={ui.formEnd}>
              <button type="button" data-kind="primary" onClick={stay}>
                Stay on this page
              </button>
              <button type="button" onClick={leave}>
                Leave without saving
              </button>
            </div>
          </div>
        </Dialog>
      )}
    </LeaveGuard>
  );
}
