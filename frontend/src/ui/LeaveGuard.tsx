import type { ReactNode } from "react";
import { type BlockerFunction, useBeforeUnload, useBlocker } from "react-router";

interface Props {
  /** Which ways out need an answer. */
  blocks: BlockerFunction;
  children: (answer: { stay: () => void; leave: () => void }) => ReactNode;
}

/** While it is on the page, the user cannot leave without an answer. For a reload, the browser asks. */
export function LeaveGuard({ blocks, children }: Props) {
  const blocker = useBlocker(blocks);
  useBeforeUnload((event) => event.preventDefault());
  if (blocker.state !== "blocked") return null;
  return children({ stay: () => blocker.reset(), leave: () => blocker.proceed() });
}
