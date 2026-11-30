import type {
  Alignment as AlignmentReport,
  AlignmentCheck,
  AlignmentStatus,
} from "./api/types";
import type { HighlightTarget } from "./highlight";

const STATUS_TEXT: Record<AlignmentStatus, string> = {
  aligned: "Aligned",
  differs: "Differs",
  unknown: "Not enough information",
};

const STATUS_SYMBOL: Record<AlignmentStatus, string> = {
  aligned: "✓",
  differs: "≠",
  unknown: "–",
};

const STATUS_CLASS: Record<AlignmentStatus, string> = {
  aligned: "text-teal",
  differs: "text-ink",
  unknown: "text-muted",
};

// Informational comparison only: statuses are written out and symbols repeat
// them for quick scanning; no state implies a verdict or a coverage figure.
export default function Alignment({
  alignment,
  onShow,
  canShow,
}: {
  alignment: AlignmentReport;
  onShow: (target: HighlightTarget) => void;
  canShow: (page: number, line: number, text: string) => boolean;
}) {
  const rows: { label: string; check: AlignmentCheck }[] = [
    { label: "Title", check: alignment.title },
    { label: "Seniority", check: alignment.seniority },
    { label: "Experience", check: alignment.experience },
  ];

  return (
    <section className="mt-10 border-t border-rule pt-10" aria-labelledby="alignment-heading">
      <h2
        id="alignment-heading"
        className="font-serif text-2xl font-semibold text-ink"
      >
        Alignment
      </h2>
      <p className="mt-1 text-sm italic text-muted">
        Informational only. Alignment never changes the coverage figure.
      </p>

      <ul className="mt-6 list-none space-y-3">
        {rows.map(({ label, check }) => {
          const resumePage = check.resume_evidence.page;
          const resumeLine = check.resume_evidence.line;
          const resumeText = check.resume_evidence.text;
          return (
            <li key={label} className="rounded-sm border border-rule bg-paper p-3">
              <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-sm">
                <span className="font-semibold text-ink">{label}</span>
                <span aria-hidden="true" className={STATUS_CLASS[check.status]}>
                  {STATUS_SYMBOL[check.status]}
                </span>
                <span className={STATUS_CLASS[check.status]}>
                  {STATUS_TEXT[check.status]}
                </span>
              </p>
              <div className="mt-2 grid min-w-0 gap-2 min-[700px]:grid-cols-2">
                <Evidence
                  label="JD evidence"
                  text={check.jd_evidence.text}
                  where={
                    check.jd_evidence.line === null
                      ? null
                      : `line ${check.jd_evidence.line}`
                  }
                />
                <Evidence
                  label="Resume evidence"
                  text={check.resume_evidence.text}
                  where={
                    resumePage === null || resumeLine === null
                      ? null
                      : `page ${resumePage}, line ${resumeLine}`
                  }
                />
              </div>
              {resumePage !== null && resumeLine !== null && resumeText !== null && canShow(resumePage, resumeLine, resumeText) && (
                <p className="mt-2">
                  <button
                    type="button"
                    onClick={() =>
                      onShow({
                        page: resumePage,
                        line: resumeLine,
                        startChar: null,
                        endChar: null,
                        label,
                      })
                    }
                    className="min-h-11 rounded-sm border border-ink px-3 py-2 text-xs font-medium text-ink transition-colors duration-150 hover:bg-paper-dim focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
                  >
                    Show in text
                  </button>
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Evidence({
  label,
  text,
  where,
}: {
  label: string;
  text: string | null;
  where: string | null;
}) {
  const location = where === null ? "no clear location" : where;
  return (
    <p className="min-w-0 text-sm text-muted [overflow-wrap:anywhere]">
      <span className="font-medium text-ink">{label}</span>
      {` — ${location}`}
      {text === null ? "." : `: ${text}`}
    </p>
  );
}
