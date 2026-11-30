import type { Finding, FindingSeverity } from "./api/types";
import type { HighlightTarget } from "./highlight";

const SEVERITY_TEXT: Record<FindingSeverity, string> = {
  warning: "Warning",
  info: "Info",
};

const SEVERITY_SYMBOL: Record<FindingSeverity, string> = {
  warning: "⚠",
  info: "ℹ",
};

const SEVERITY_CLASS: Record<FindingSeverity, string> = {
  warning: "text-vermilion",
  info: "text-muted",
};

// Format notes from the report, in the order the backend produced them.
// Severity is written out next to an aria-hidden symbol, so it is never
// colour alone; the notes are informational and never touch the coverage
// figure.
export default function Findings({
  findings,
  onShow,
  canShow,
}: {
  findings: Finding[];
  onShow: (target: HighlightTarget) => void;
  canShow: (finding: Finding) => boolean;
}) {
  return (
    <section className="mt-10 border-t border-rule pt-10" aria-labelledby="findings-heading">
      <h2 id="findings-heading" className="font-serif text-2xl font-semibold text-ink">
        Format findings
      </h2>
      <p className="mt-1 text-sm italic text-muted">
        Notes on how a parser may read this file. They do not change the coverage
        figure.
      </p>

      {findings.length === 0 ? (
        <p className="mt-6 text-sm text-muted">No format findings.</p>
      ) : (
        <ul className="mt-6 list-none space-y-3">
          {findings.map((finding) => (
            <li
              key={finding.id}
              id={`finding-${finding.id}`}
              className="rounded-sm border border-rule bg-paper p-3 [overflow-wrap:anywhere]"
            >
              <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                <span className="font-semibold text-ink">{finding.title}</span>
                <span
                  aria-hidden="true"
                  className={SEVERITY_CLASS[finding.severity]}
                >
                  {SEVERITY_SYMBOL[finding.severity]}
                </span>
                <span className={`text-xs ${SEVERITY_CLASS[finding.severity]}`}>
                  {SEVERITY_TEXT[finding.severity]}
                </span>
              </p>
              <p className="mt-1 text-sm leading-relaxed text-ink">{finding.detail}</p>
              <p className="mt-2 text-sm text-muted">
                <span className="font-medium text-ink">Evidence</span>
                {` — page ${finding.location.page}, line ${finding.location.line}: `}
                {finding.evidence.text}
              </p>
              <p className="mt-1 text-sm text-muted">
                <span className="font-medium text-ink">Suggested fix</span>
                {`: ${finding.fix}`}
              </p>
              {canShow(finding) && (
                <p className="mt-2">
                  <button
                    type="button"
                    onClick={() =>
                      onShow({
                        page: finding.location.page,
                        line: finding.location.line,
                        startChar: null,
                        endChar: null,
                        label: finding.title,
                      })
                    }
                    className="min-h-11 rounded-sm border border-ink px-3 py-2 text-xs font-medium text-ink transition-colors duration-150 hover:bg-paper-dim focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
                  >
                    Show in text
                  </button>
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
