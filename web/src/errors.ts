/**
 * Designed copy for every backend error code (SPEC §5) and the two client-side
 * states: the backend not being reachable, and an unexpected failure.
 *
 * Wording is calm and specific; it never repeats file or JD text, never blames
 * the user, and never uses vendor names. `subject` says which input the error
 * concerns so the panel can point at the right field.
 */

export type ErrorSubject = "resume" | "job_description" | "request";

export type ErrorScreen = {
  title: string;
  happened: string;
  todo: string;
  subject: ErrorSubject;
};

export const SUBJECT_LABEL: Record<ErrorSubject, string> = {
  resume: "This concerns your resume file.",
  job_description: "This concerns the job description.",
  request: "This concerns the request as a whole.",
};

const UNKNOWN_SCREEN: ErrorScreen = {
  title: "Something unexpected happened",
  happened: "The analysis could not be completed.",
  todo: "Try again. If it keeps happening, restart the backend with `uv run ats`.",
  subject: "request",
};

export const ERROR_SCREENS: Record<string, ErrorScreen> = {
  unsupported_type: {
    title: "That file type is not supported",
    happened: "Only PDF and DOCX files can be analyzed.",
    todo: "Choose a PDF or DOCX file and submit it again.",
    subject: "resume",
  },
  too_large: {
    title: "That file is too large",
    happened: "The file is over the 5 MB limit.",
    todo: "Use a smaller file under 5 MB and submit it again.",
    subject: "resume",
  },
  too_many_pages: {
    title: "That document has too many pages",
    happened: "The document is over the 10-page limit.",
    todo: "Shorten the resume to 10 pages or fewer and submit it again.",
    subject: "resume",
  },
  encrypted_pdf: {
    title: "That PDF is password-protected",
    happened: "The PDF cannot be read while it is encrypted.",
    todo: "Remove the password protection, save a copy, and submit that file.",
    subject: "resume",
  },
  no_extractable_text: {
    title: "No text could be read",
    happened: "The file appears to be scanned images or contains no readable text.",
    todo: "Submit a text-based PDF or DOCX, or run text recognition on the file first.",
    subject: "resume",
  },
  bad_pdf: {
    title: "That PDF could not be read",
    happened: "The file appears to be corrupt or uses an unsupported PDF structure.",
    todo: "Open it in a PDF reader, save a fresh copy, and submit that copy.",
    subject: "resume",
  },
  bad_docx: {
    title: "That DOCX could not be read",
    happened: "The file appears to be malformed or uses an unusual DOCX structure.",
    todo: "Open it in a word processor, save a fresh .docx copy, and submit that copy.",
    subject: "resume",
  },
  jd_too_short: {
    title: "The job description is too short",
    happened: "It needs at least 200 non-space characters to compare terms.",
    todo: "Paste the full job description, including responsibilities and requirements.",
    subject: "job_description",
  },
  jd_too_long: {
    title: "The job description is too long",
    happened: "It is over the 20,000-character limit.",
    todo: "Paste only the relevant parts of the description, up to 20,000 characters.",
    subject: "job_description",
  },
  invalid_request: {
    title: "The request was incomplete",
    happened: "One of the required fields was missing or malformed.",
    todo: "Choose a resume, paste the job description, and submit again.",
    subject: "request",
  },
  network: {
    title: "Backend not reachable",
    happened:
      "The page could not reach the local backend. Nothing was sent anywhere.",
    todo: "Start it with `uv run ats` in a terminal, then submit again.",
    subject: "request",
  },
  unknown: UNKNOWN_SCREEN,
};

export function errorScreen(code: string | null): ErrorScreen {
  if (code === null) {
    return UNKNOWN_SCREEN;
  }
  return ERROR_SCREENS[code] ?? UNKNOWN_SCREEN;
}
