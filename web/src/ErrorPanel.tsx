import type { RefObject } from "react";

import { errorScreen, SUBJECT_LABEL } from "./errors";

// Designed error screen: plain title, what happened, one concrete next step,
// and a way back to the form with the inputs kept. Severity is carried by the
// word "Error" and an aria-hidden symbol, never by colour alone.
export default function ErrorPanel({
  code,
  alertRef,
  onRetry,
}: {
  code: string | null;
  alertRef: RefObject<HTMLDivElement | null>;
  onRetry: () => void;
}) {
  const screen = errorScreen(code);

  return (
    <div
      ref={alertRef}
      role="alert"
      tabIndex={-1}
      className="mt-10 rounded-sm border-l-2 border-vermilion bg-paper-dim p-4 text-ink [overflow-wrap:anywhere] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
    >
      <p className="text-sm">
        <span aria-hidden="true" className="text-vermilion">
          ⚠
        </span>{" "}
        <span className="font-semibold text-vermilion">Error</span>
      </p>
      <h2 className="mt-1 font-serif text-xl font-semibold text-ink">{screen.title}</h2>
      <p className="mt-2 text-sm leading-relaxed">{screen.happened}</p>
      <p className="mt-2 text-sm leading-relaxed">
        <span className="font-semibold">What to do</span>
        {`: ${screen.todo}`}
      </p>
      <p className="mt-2 text-sm text-muted">{SUBJECT_LABEL[screen.subject]}</p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-3 min-h-11 rounded-sm border border-ink px-4 py-3 text-sm font-medium text-ink transition-colors duration-150 hover:bg-paper focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
      >
        Try again
      </button>
    </div>
  );
}
