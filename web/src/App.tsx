import { useEffect, useMemo, useRef, useState, type DragEvent, type FormEvent } from "react";

import Alignment from "./Alignment";
import Coverage from "./Coverage";
import ErrorPanel from "./ErrorPanel";
import Findings from "./Findings";
import JdDiff from "./JdDiff";
import Suggestions from "./Suggestions";
import type {
  AnalysisReport,
  ContactItem,
  ErrorEnvelope,
  Health,
  ReadingOrder,
  SectionFinding,
  SectionName,
} from "./api/types";
import { lineContains, lineRange, type HighlightSpan, type HighlightTarget } from "./highlight";

const MAX_FILE_BYTES = 5 * 1024 * 1024; // convenience mirror of the server limit

const ACCEPT =
  ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";

// First two tab stops. Off-screen until focused, then pinned to the top left.
const SKIP_LINK_CLASS =
  "inline-flex min-h-11 items-center rounded-sm bg-ink px-4 py-3 text-sm font-medium text-paper focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";

type BackendStatus =
  | { state: "checking" }
  | { state: "ready"; version: string; limits: Health["limits"] }
  | { state: "unreachable" };

type Phase =
  | { state: "idle" }
  | { state: "analyzing" }
  | { state: "report"; report: AnalysisReport }
  | { state: "error"; code: string | null };

export default function App() {
  const [backend, setBackend] = useState<BackendStatus>({ state: "checking" });
  const [phase, setPhase] = useState<Phase>({ state: "idle" });
  const [file, setFile] = useState<File | null>(null);
  const [jobDescription, setJobDescription] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [highlight, setHighlight] = useState<HighlightTarget | null>(null);
  const [copyStatus, setCopyStatus] = useState<"copied" | "failed" | null>(null);

  // The exact span to mark in the chosen page text: character offsets for a
  // matched term, the whole line for findings and alignment evidence.
  const activeSpan = useMemo<HighlightSpan | null>(() => {
    if (highlight === null || phase.state !== "report") {
      return null;
    }
    const page = phase.report.extracted_text.pages[highlight.page - 1];
    if (page === undefined) {
      return null;
    }
    const order = phase.report.reading_order[highlight.page - 1];
    const text = order === "column" ? page.column_text : page.row_text;
    if (text === null) {
      return null;
    }
    if (highlight.startChar !== null && highlight.endChar !== null) {
      return {
        page: highlight.page,
        start: highlight.startChar,
        end: highlight.endChar,
      };
    }
    const range = lineRange(text, highlight.line);
    return range === null
      ? null
      : { page: highlight.page, start: range[0], end: range[1] };
  }, [highlight, phase]);

  const announcement =
    highlight === null
      ? ""
      : `Showing ${highlight.label} on page ${highlight.page}, line ${highlight.line}`;

  const limits = backend.state === "ready" ? backend.limits : null;
  const jdNonSpaceCount = jobDescription.replace(/\s/g, "").length;
  const jdTooShort =
    limits !== null && jdNonSpaceCount < limits.min_jd_chars;

  const resultHeadingRef = useRef<HTMLHeadingElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // /api/health on load: the status line stays from the Day 1 shell.
  useEffect(() => {
    const controller = new AbortController();
    async function checkHealth(): Promise<void> {
      try {
        const response = await fetch("/api/health", { signal: controller.signal });
        if (!response.ok) {
          setBackend({ state: "unreachable" });
          return;
        }
        const health = (await response.json()) as Health;
        setBackend({ state: "ready", version: health.version, limits: health.limits });
      } catch {
        if (!controller.signal.aborted) {
          setBackend({ state: "unreachable" });
        }
      }
    }
    void checkHealth();
    return () => {
      controller.abort();
    };
  }, []);

  // Elapsed timer while analyzing (SPEC §2: indeterminate state, no fake progress).
  const analyzing = phase.state === "analyzing";
  // True when no page produced a column order: one block plus the note.
  const everyPageSameOrder =
    phase.state === "report" &&
    phase.report.extracted_text.pages.every((page) => page.column_text === null);
  useEffect(() => {
    if (!analyzing) {
      return;
    }
    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      setElapsedMs(Date.now() - startedAt);
    }, 250);
    return () => {
      window.clearInterval(timer);
    };
  }, [analyzing]);

  // Move focus to the result or the error after submit (SPEC §2 accessibility).
  useEffect(() => {
    if (phase.state === "report") {
      resultHeadingRef.current?.focus();
    } else if (phase.state === "error") {
      alertRef.current?.focus();
    }
  }, [phase]);

  // Escape removes the highlight wherever focus sits.
  useEffect(() => {
    if (highlight === null) {
      return;
    }
    function onKeyDown(event: KeyboardEvent): void {
      if (event.key === "Escape") {
        setHighlight(null);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [highlight]);

  // Move focus to the chosen page panel and bring the mark into view after
  // the highlight renders.
  useEffect(() => {
    if (highlight === null || phase.state !== "report") {
      return;
    }
    const order = phase.report.reading_order[highlight.page - 1] ?? "row";
    const panel = document.getElementById(`page-${highlight.page}-${order}`);
    if (panel !== null) {
      panel.focus({ preventScroll: true });
      const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      panel.scrollIntoView({
        block: "center",
        behavior: reducedMotion ? "auto" : "smooth",
      });
    }
  }, [highlight, phase]);

  function pickFile(next: File | null): void {
    setFile(next);
    if (phase.state !== "idle") {
      setPhase({ state: "idle" });
    }
  }

  function onDrop(event: DragEvent<HTMLButtonElement>): void {
    event.preventDefault();
    setDragOver(false);
    const dropped = event.dataTransfer.files[0];
    if (dropped !== undefined) {
      pickFile(dropped);
    }
  }

  function onDragLeaveZone(event: DragEvent<HTMLButtonElement>): void {
    // Fires again for every child the pointer crosses; only leave zones count.
    const leaving = event.relatedTarget as Node | null;
    if (!event.currentTarget.contains(leaving)) {
      setDragOver(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (file === null) {
      setPhase({ state: "error", code: "invalid_request" });
      return;
    }
    // Convenience checks only: the server decides, and the same problems are
    // handled there too when the client check cannot hoodwink-proof the file.
    if (file.size > MAX_FILE_BYTES) {
      setPhase({ state: "error", code: "too_large" });
      return;
    }
    if (!/\.(pdf|docx)$/i.test(file.name)) {
      setPhase({ state: "error", code: "unsupported_type" });
      return;
    }

    setElapsedMs(0);
    setHighlight(null);
    setCopyStatus(null);
    setPhase({ state: "analyzing" });
    const controller = new AbortController();
    try {
      const form = new FormData();
      form.append("resume", file);
      form.append("job_description", jobDescription);
      const response = await fetch("/api/analyze", {
        method: "POST",
        body: form,
        signal: controller.signal,
      });
      if (!response.ok) {
        let code: string | null = null;
        try {
          const body = (await response.json()) as Partial<ErrorEnvelope>;
          if (typeof body.code === "string" && body.code) {
            code = body.code;
          }
        } catch {
          // A malformed envelope gets the generic fallback screen.
        }
        setPhase({ state: "error", code });
        return;
      }
      const report = (await response.json()) as AnalysisReport;
      setPhase({ state: "report", report });
    } catch {
      setPhase({ state: "error", code: "network" });
    }
  }

  function canShowOnLine(pageNumber: number, line: number, needle: string): boolean {
    if (phase.state !== "report") {
      return false;
    }
    const page = phase.report.extracted_text.pages[pageNumber - 1];
    if (page === undefined) {
      return false;
    }
    const order = phase.report.reading_order[pageNumber - 1];
    const text = order === "column" ? page.column_text : page.row_text;
    return text !== null && lineContains(text, line, needle);
  }

  async function copyReport(): Promise<void> {
    if (phase.state !== "report") {
      return;
    }
    const text = JSON.stringify(phase.report, null, 2);
    try {
      if (typeof navigator.clipboard?.writeText === "function") {
        await navigator.clipboard.writeText(text);
        setCopyStatus("copied");
        return;
      }
    } catch {
      // Fall through to the selection-based copy below.
    }
    let copied = false;
    let area: HTMLTextAreaElement | null = null;
    try {
      area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      copied = document.execCommand("copy");
    } catch {
      copied = false;
    } finally {
      area?.remove();
    }
    setCopyStatus(copied ? "copied" : "failed");
  }

  return (
    <>
      <nav aria-label="Skip links" className="absolute -top-24 left-4 z-10 flex flex-wrap gap-2 focus-within:top-4">
        <a href="#main-content" className={SKIP_LINK_CLASS}>
          Skip to main
        </a>
        {phase.state === "report" && (
          <a href="#results" className={SKIP_LINK_CLASS}>
            Skip to results
          </a>
        )}
      </nav>
      <div className="mx-auto max-w-5xl px-5 py-10 sm:px-8 sm:py-14">
      {/* Title block */}
      <header>
        <h1 className="font-serif text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
          ats-scanner
        </h1>
        <p className="mt-3 max-w-prose text-balance text-muted">
          Compares a resume against a job description on your machine and shows the
          evidence.
        </p>
        <p className="mt-2 text-sm text-muted" role="status">
          {backend.state === "checking" && "Checking backend\u2026"}
          {backend.state === "ready" && `Backend version ${backend.version}`}
          {backend.state === "unreachable" &&
            "Backend not reachable. Start it with `uv run ats` and reload."}
        </p>
      </header>

      <main id="main-content">
      <form
        onSubmit={(event) => void submit(event)}
        aria-labelledby="upload-heading"
        className="mt-10 border-t border-rule pt-10"
      >
        <h2 id="upload-heading" className="sr-only">
          Upload a resume and job description
        </h2>
        {/* The drop zone is a real button: Enter/Space and drag/drop both open
            or set the same file input. The input stays out of the tab order. */}
        <label htmlFor="resume-file" className="block font-medium text-ink">
          Resume: one PDF or DOCX file
        </label>
        <input
          ref={fileInputRef}
          id="resume-file"
          name="resume"
          type="file"
          accept={ACCEPT}
          tabIndex={-1}
          className="sr-only"
          onChange={(event) => pickFile(event.target.files?.[0] ?? null)}
        />
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={onDragLeaveZone}
          onDrop={onDrop}
          className={
            dragOver
              ? "mt-3 flex min-h-44 w-full flex-col items-start gap-3 rounded-sm border-2 border-solid border-ink bg-paper p-4 text-left transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
              : "mt-3 flex min-h-44 w-full flex-col items-start gap-3 rounded-sm border border-dashed border-muted bg-paper p-4 text-left transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
          }
        >
          <span className="inline-flex min-h-11 items-center rounded-sm border border-ink px-4 py-3 font-medium text-ink transition-colors duration-150 hover:bg-paper-dim">
            Choose a PDF or DOCX file
          </span>
          {dragOver && <span className="font-medium text-ink">Drop to select</span>}
          <span className="text-sm text-muted">You can also drop the file here.</span>
        </button>

        <p className="mt-4 text-sm text-muted">Maximum size: 5 MB.</p>
        {file !== null && (
          <p className="mt-1 text-sm text-muted">
            {file.name}, {Math.ceil(file.size / 1024)} KB
          </p>
        )}
        <p className="mt-1 text-sm text-muted">
          Your resume is processed on this computer and is not saved.
        </p>

        <div className="mt-8">
          <label htmlFor="job-description" className="block font-medium text-ink">
            Job description: paste the full text
          </label>
          <p id="job-description-hint" className="mt-1 text-sm text-muted">
            {limits !== null
              ? `At least ${limits.min_jd_chars.toLocaleString()} non-space characters, up to ${limits.max_jd_chars.toLocaleString()} characters.`
              : "Paste the job description you are comparing against."}
          </p>
          <textarea
            id="job-description"
            name="job_description"
            rows={10}
            value={jobDescription}
            onChange={(event) => setJobDescription(event.target.value)}
            aria-describedby="job-description-hint job-description-count"
            className="mt-3 w-full rounded-sm border border-rule bg-paper p-3 text-sm leading-relaxed text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
          />
          <p id="job-description-count" className="mt-1 text-sm text-muted" role="status">
            {jdNonSpaceCount.toLocaleString()} non-space characters
            {jdTooShort && " — add more text to enable analysis."}
          </p>
          <p className="mt-1 text-sm text-muted">
            Your job description is processed on this computer and is not saved.
          </p>
        </div>

        <button
          type="submit"
          disabled={analyzing || jdTooShort}
          className="mt-8 min-h-11 rounded-sm bg-ink px-5 py-3 font-medium text-paper transition-opacity duration-150 hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:cursor-not-allowed disabled:opacity-50"
        >
          Analyze locally
        </button>
      </form>

      {phase.state === "error" && (
        <ErrorPanel
          code={phase.code}
          alertRef={alertRef}
          onRetry={() => setPhase({ state: "idle" })}
        />
      )}
      {analyzing && (
        <p className="mt-10 text-sm text-muted" role="status">
          Analyzing locally… {Math.floor(elapsedMs / 1000)} s
        </p>
      )}

      {phase.state === "report" && (
        <>
          <section
            id="results"
            aria-labelledby="results-heading"
            tabIndex={-1}
            className="mt-10 border-t border-rule pt-10 focus:outline-none"
          >
            <h2
              id="results-heading"
              ref={resultHeadingRef}
              tabIndex={-1}
              className="font-serif text-2xl font-semibold text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
            >
              What the parser could find
            </h2>
            <p className="mt-1 text-sm italic text-muted">
              Sections and contact details detected in the extracted text.
            </p>
            <div className="mt-4">
              <button
                type="button"
                onClick={() => void copyReport()}
                className="min-h-11 rounded-sm border border-ink px-4 py-3 text-sm font-medium text-ink transition-colors duration-150 hover:bg-paper-dim focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
              >
                Copy report
              </button>
              <p className="mt-1 text-sm text-muted">
                Copies the full report, including text from your resume and the job
                description, to your clipboard.
              </p>
              {copyStatus !== null && (
                <p role="status" className="mt-1 text-sm text-ink">
                  {copyStatus === "copied" ? "Copied" : "Could not copy"}
                </p>
              )}
            </div>
            <p role="status" className="mt-2 text-sm text-muted [overflow-wrap:anywhere]">
              {announcement}
            </p>
            {highlight !== null && (
              <p className="mt-1">
                <button
                  type="button"
                  onClick={() => setHighlight(null)}
                  className="min-h-11 rounded-sm border border-ink px-3 py-2 text-xs font-medium text-ink transition-colors duration-150 hover:bg-paper-dim focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
                >
                  Clear highlight
                </button>
              </p>
            )}
            <p className="mt-4 text-sm text-muted [overflow-wrap:anywhere]">
              {readingOrderSentence(phase.report.reading_order)}
            </p>
            <div className="mt-6 grid min-w-0 gap-6 min-[900px]:grid-cols-2">
              <div className="min-w-0">
                <h3 className="font-semibold text-ink">Sections</h3>
                <ul className="mt-2 list-none space-y-1 text-sm">
                  {phase.report.sections.map((finding) => (
                    <FindingRow
                      key={finding.name}
                      found={finding.found}
                      label={sectionRowLabel(finding)}
                    />
                  ))}
                </ul>
              </div>
              <div className="min-w-0">
                <h3 className="font-semibold text-ink">Contact</h3>
                <ul className="mt-2 list-none space-y-1 text-sm">
                  <FindingRow
                    found={phase.report.contact.email.found}
                    label={contactRowLabel("Email", phase.report.contact.email)}
                  />
                  <FindingRow
                    found={phase.report.contact.phone.found}
                    label={contactRowLabel("Phone", phase.report.contact.phone)}
                  />
                  <FindingRow
                    found={phase.report.contact.linkedin.found}
                    label={contactRowLabel("LinkedIn", phase.report.contact.linkedin)}
                  />
                </ul>
              </div>
            </div>
          </section>

          <Coverage
            score={phase.report.score}
            terms={phase.report.terms}
            onShow={(target) => setHighlight(target)}
          />
          <Alignment
            alignment={phase.report.alignment}
            onShow={(target) => setHighlight(target)}
            canShow={canShowOnLine}
          />
          <Findings
            findings={phase.report.findings}
            onShow={(target) => setHighlight(target)}
            canShow={(finding) =>
              canShowOnLine(
                finding.location.page,
                finding.location.line,
                finding.evidence.text,
              )
            }
          />
          <Suggestions
            suggestions={phase.report.suggestions}
            findings={phase.report.findings}
          />

          <JdDiff jd={phase.report.jd} />

          <section aria-labelledby="ats-view-heading" className="mt-10 border-t border-rule pt-10">
          <h2 id="ats-view-heading" className="font-serif text-2xl font-semibold text-ink">
            What the ATS sees
          </h2>
          <p className="mt-1 text-sm italic text-muted">
            Plain-text extraction, the way many parsers read a file. Real systems
            differ.
          </p>
          <p className="mt-4 text-sm text-muted [overflow-wrap:anywhere]">
            {phase.report.meta.filename} · {phase.report.meta.page_count}{" "}
            {phase.report.meta.page_count === 1 ? "page" : "pages"} ·{" "}
            {phase.report.meta.method} ·{" "}
            {phase.report.extracted_text.char_count.toLocaleString()} characters ·{" "}
            {phase.report.meta.duration_ms} ms
          </p>

          {phase.report.meta.warnings.length > 0 && (
            <ul className="mt-4 list-none space-y-1 text-sm text-ink">
              {phase.report.meta.warnings.map((warning, index) => (
                <li
                  key={`${warning.code}-${warning.page ?? "file"}-${index}`}
                  className="[overflow-wrap:anywhere]"
                >
                  <span aria-hidden="true" className="text-vermilion">
                    ⚠
                  </span>{" "}
                  <strong className="font-semibold">Layout note</strong>
                  {warning.page !== null && <> (page {warning.page})</>}:{" "}
                  {warning.message}
                </li>
              ))}
            </ul>
          )}

          <div className="mt-6 space-y-10">
            {phase.report.extracted_text.pages.map((page) => {
              const order =
                phase.report.reading_order[page.page_number - 1] ?? "row";
              const pageHighlight =
                activeSpan !== null && activeSpan.page === page.page_number
                  ? activeSpan
                  : null;
              return (
                <article key={page.page_number}>
                  <h3 className="font-serif text-lg font-semibold text-ink">
                    Page {page.page_number}
                  </h3>
                  {/* Two labelled blocks side by side from 900 px up, stacked
                      below that. column_text is read one column at a time; the
                      row text is read straight across the page. */}
                  <div className="mt-3 grid min-w-0 gap-6 min-[900px]:grid-cols-2">
                    <div
                      className={
                        page.column_text === null
                          ? "min-w-0 min-[900px]:col-span-2"
                          : "min-w-0"
                      }
                    >
                      <ExtractBlock
                        heading="Row order"
                        text={page.row_text}
                        panelId={`page-${page.page_number}-row`}
                        highlight={order === "row" ? pageHighlight : null}
                      />
                    </div>
                    {page.column_text !== null && (
                      <ExtractBlock
                        heading="Column order"
                        text={page.column_text}
                        panelId={`page-${page.page_number}-column`}
                        highlight={order === "column" ? pageHighlight : null}
                      />
                    )}
                  </div>
                  {!everyPageSameOrder && page.column_text === null && (
                    <p className="mt-2 text-sm text-muted">
                      No column order produced for this page: no clear two-column
                      layout was detected.
                    </p>
                  )}
                </article>
              );
            })}
          </div>
          {everyPageSameOrder && (
            <p className="mt-4 text-sm text-muted">
              No column order produced for this page: no clear two-column layout
              was detected.
            </p>
          )}
          </section>

          <p className="mt-10 border-t border-rule pt-6 text-sm text-muted [overflow-wrap:anywhere]">
            Engine {phase.report.engine_version} · dictionary v{phase.report.dictionary_version} · report{" "}
            {phase.report.content_hash.slice(0, 12)}
          </p>
        </>
      )}
      </main>
      </div>
    </>
  );
}

function ExtractBlock({
  heading,
  text,
  panelId,
  highlight,
}: {
  heading: string;
  text: string;
  panelId: string;
  highlight: { start: number; end: number } | null;
}) {
  const start =
    highlight === null ? 0 : Math.max(0, Math.min(highlight.start, text.length));
  const end =
    highlight === null ? 0 : Math.max(start, Math.min(highlight.end, text.length));
  const marked = highlight !== null && end > start;

  return (
    <div>
      <h4 className="font-semibold text-ink">{heading}</h4>
      <p className="mt-0.5 text-xs italic text-muted">
        possible extractor outputs
      </p>
      <pre
        id={panelId}
        tabIndex={-1}
        className="mt-2 max-h-96 min-w-0 max-w-full overflow-auto whitespace-pre-wrap rounded-sm border border-rule bg-paper-dim p-4 font-mono text-sm leading-relaxed text-ink [overflow-wrap:anywhere] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
      >
        {marked ? (
          <>
            {text.slice(0, start)}
            <mark className="bg-paper text-ink underline decoration-vermilion decoration-2">
              {text.slice(start, end)}
            </mark>
            {text.slice(end)}
          </>
        ) : (
          text
        )}
      </pre>
    </div>
  );
}

const SECTION_LABELS: Record<SectionName, string> = {
  contact: "Contact",
  summary: "Summary",
  experience: "Experience",
  education: "Education",
  skills: "Skills",
  projects: "Projects",
  certifications: "Certifications",
};

// "Read in column order." when every page agrees, otherwise per page.
function readingOrderSentence(order: ReadingOrder[]): string {
  const first = order[0];
  if (first !== undefined && order.every((entry) => entry === first)) {
    return first === "column" ? "Read in column order." : "Read in row order.";
  }
  const parts = order.map((entry, index) => `${entry} order on page ${index + 1}`);
  return `Read in ${parts.join(", ")}.`;
}

// Text-only rows: the words "found"/"not found" carry the state, the
// aria-hidden symbol only repeats it, so colour is never the sole signal.
function FindingRow({ found, label }: { found: boolean; label: string }) {
  return (
    <li className="flex gap-2 [overflow-wrap:anywhere]">
      <span
        aria-hidden="true"
        className={found ? "text-teal" : "text-muted"}
      >
        {found ? "✓" : "–"}
      </span>
      <span className={found ? "text-ink" : "text-muted"}>{label}</span>
    </li>
  );
}

function sectionRowLabel(finding: SectionFinding): string {
  const name = SECTION_LABELS[finding.name];
  if (!finding.found) {
    return `${name} — not found`;
  }
  if (finding.heading === null) {
    // The contact section has no heading; its details are in the Contact list.
    return `${name} — found`;
  }
  const where =
    finding.page !== null && finding.line !== null
      ? ` (page ${finding.page}, line ${finding.line})`
      : "";
  return `${name} — found as "${finding.heading}"${where}`;
}

function contactRowLabel(name: string, item: ContactItem): string {
  if (!item.found || item.value === null) {
    return `${name} — not found`;
  }
  const where =
    item.page !== null && item.line !== null
      ? ` (page ${item.page}, line ${item.line})`
      : "";
  return `${name} — ${item.value}${where}`;
}
