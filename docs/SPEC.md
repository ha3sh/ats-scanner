# ATS Resume Scanner — v1 Specification

Project: `ats-scanner`. Python package: `ats_scanner` (src layout). Console
scripts: `ats`, `ats-build`, `ats-dev`.

Status: plan of record. Nothing implemented yet.

v1 is a local-only tool that compares one resume against one job description and
reports transparent, deterministic findings. It does not claim to reproduce any
employer's applicant tracking system.

## 1. Scope

### In scope

- One resume, PDF or DOCX, uploaded by the job seeker.
- One pasted plain-text job description.
- Single-user, single-page local web app.
- English only.
- **Software/tech roles only.** The skills dictionary is scoped to software and
  tech job families (languages, frameworks, infrastructure, data, tooling,
  practices, and common role titles). Other domains are out of scope for v1.
- Deterministic scoring: the same resume and JD always produce the same report.

### Out of scope

- OCR for scanned or image-only PDFs.
- Fetching a JD from a URL, LinkedIn import, or any network retrieval.
- Accounts, history, saved reports, database, analytics, PDF export, charts.
- LLM-based scoring or suggestions. The seam exists; the implementation does not.
- Bulk/recruiter mode, candidate ranking, multi-resume comparison.
- Internationalization, non-English resumes and JDs.
- Hosted deployment. If the tool is ever hosted, the privacy guarantees in
  section 6 must be revisited first.
- Non-tech occupations and their skill vocabularies.

## 2. User flow

1. The user runs `uv run ats`. The launcher binds to `127.0.0.1` and opens the
   browser.
2. Upload screen: a drop zone for one PDF or DOCX, a textarea for the JD, the
   privacy note, and the limits (5 MB, 10 pages, 20k JD characters).
3. The user submits. While the request is in flight the UI shows an
   indeterminate "Analyzing locally…" state with an elapsed timer. No staged or
   fake progress.
4. The report screen appears with the layout described below.
5. A "What the ATS sees" tab shows the plain extracted text. Its caption reads:
   "Plain-text extraction, the way many parsers read a file. Real systems
   differ."
6. Refreshing the page drops the report. There is no history and nothing to
   delete.

### Wording rules

- No vendor names (any ATS maker, tool, or product) appear anywhere in the UI.
- The headline metric is never called an "ATS score"; see section 3.
- The generic word "ATS" may appear only where factual: the product name and the
  "What the ATS sees" tab (with the caption above).
- Row-order and column-order views are always captioned "possible extractor
  outputs" and framed as what a text extractor could produce — never as what a
  specific system does.

### Report screen contents

Left rail, sticky:

- One-line verdict and which resume/JD the report is based on.
- Headline metric as a ring showing the **weighted coverage percentage**, with
  the definition visible on the same screen. The caption under the ring reads:
  `Required terms: X of Y · Other terms: A of B · required terms count double.`
  There is no standalone fraction such as "31 of 41 terms".
- A small determinism footer line: engine version, dictionary version, and the
  report content hash. There is no re-run control; byte-identical reruns are
  proven by tests, not by a button.
- The top 3–5 prioritized fixes, each tied to a finding.

Main column:

- Matched terms, with the resume context where each was found.
- Missing terms, each with the JD sentence it came from.
- Section detection summary.
- Format and parse findings grouped by severity, each with evidence and a fix.
- Title/seniority and experience alignment as **informational findings**,
  visually separate from the headline. They never change the score.
- The row-order and column-order views of the page, each captioned "possible
  extractor outputs" (see section 4).
- A JD-cleaning diff view: the JD as pasted, and the JD after boilerplate
  cleaning, so the denominator is auditable.
- A copy-report action that hands the full report JSON to the clipboard.

Full width: the "What the ATS sees" tab, with the caption specified in the user
flow.

Footer: the "what this cannot tell you" block.

### Designed error states

Each error is a real screen, not a stack trace: unsupported file type, file too
large, too many pages, encrypted PDF, no extractable text, malformed DOCX, JD
too short, JD too long, invalid request. The message says what happened and what
to do next.

## 3. Scoring

The headline is **"JD term coverage"**, displayed as a ring showing the weighted
percentage. It is never labeled "ATS score" anywhere in the UI.

The headline is weighted term coverage only. Title/seniority and experience
alignment are informational findings, reported separately in `report.alignment`,
and are not part of the score.

### Pipeline

1. **Clean the JD.** Strip EEO/legal, benefits, and company-boilerplate sections
   by heading and cue detection, so "dental insurance" and "equal opportunity
   employer" do not enter the denominator.
2. **Extract candidate terms.** Tokenize, lowercase, strip punctuation, collapse
   hyphen/space variants, apply simple plural and gerund normalization. Take
   1–3-grams, drop stopwords, dedupe by maximal munch so "machine learning" does
   not also count as "learning". Cap at about 60 terms, prioritizing weight then
   frequency.
3. **Canonicalize.** Merge terms through a hand-curated
   `src/ats_scanner/data/dictionary.json` of roughly 250–350 software/tech skills
   with aliases (`postgres → postgresql`, `k8s → kubernetes`). The dictionary is
   versioned and inspectable. It is loaded once in the app wiring, validated with
   a Pydantic model, and passed into core functions as an argument. `core/` does
   no file I/O. Uncovered JD terms — words the dictionary does not know — are
   surfaced in a later step; until then, extraction is dictionary-only.
4. **Classify required vs other.**
   - A term is **required** if it sits under a requirements-type heading
     (Requirements, Qualifications, Must have) or appears in a sentence
     containing a required cue ("required", "must", "minimum", "proficiency in").
   - A **Preferred**, **Nice to have**, or **Bonus** heading means **other**,
     even if the sentence also contains a cue.
   - Known edge case: negation. "X is not required" contains the cue "required"
     and is classified as required by v1's literal matching. There is no
     negation parsing; this is documented as a known limitation.
5. **Weight.** 2.0 for required terms, 1.0 for other terms.
6. **Match.** JD terms and resume text go through ONE dictionary matcher
   (`core/terms._line_matches`): maximal munch, alias map, plural retry on the
   last token, hyphen/space equivalence and the exact_case context rule. The
   resume is read in the order the pipeline chose (column text if present, else
   row text). Before matching, its text is normalized with Unicode NFKC
   (ligatures included), soft hyphens removed, hyphenated line wraps joined
   ("Post-\ngreSQL" → "PostgreSQL") and other line breaks treated as spaces, so
   a term split across lines still matches. Evidence spans map back to the
   ORIGINAL page text: 1-based page and line, start/end character offsets and
   the resume section active at that point (from the existing section
   findings).
7. **Score.** Exact matches only; near misses never contribute.

### Formula

```
coverage = Σ weight(matched terms) / Σ weight(all terms)
```

The ring shows the weighted percentage from this formula. The report exposes the
numerator, the denominator, the integer percentage, and per-class counts:

- `score.pct` — weighted coverage percentage
- `score.covered_weight`, `score.total_weight`
- `score.required.covered`, `score.required.total`
- `score.other.covered`, `score.other.total`
- `score.definition` — the formula itself, always visible next to the ring

The UI caption is always
`Required terms: X of Y · Other terms: A of B · required terms count double.`
"Other" is the preferred/non-required weight class (1.0). Weights are exposed
as exact sums; no rounding happens in the backend. With zero JD terms the
denominator is 0, no division is performed, `pct` is 0 and `state` is
`"no_terms"`.

### Near matches

Near misses are the anti-flattery mechanism: a JD term with no match and a
close resume variant is shown as "possible match — not counted". It never
enters any numerator or denominator (`counted = false` in the report). The rule
is deliberately conservative: only single-word terms of at least 6 characters
qualify; edit distance 1 is enough, distance 2 only from 10 characters;
exact_case terms (C, Go, R) are skipped; and a variant that normalizes to a
different dictionary entry or alias is skipped, so Java is never reported as a
near miss for JavaScript. At most one variant per term is shown, chosen by the
smallest distance then lexicographic order.

### Alignment checks

These live in `src/ats_scanner/core/alignment.py` and are informational only.
`score.py` computes coverage and nothing else. The report keeps `alignment`
separate from `score`.

- **Title/seniority.** Compare JD title tokens against the resume headline and
  most recent titles; ladder intern → junior → mid → senior → lead → principal.
  Mismatches are informational findings, not score.
- **Experience.** Parse "X+ years" from the JD and estimate total months from
  resume date ranges; report `~6 yrs detected vs 5+ requested`. Informational
  only, clearly labeled an estimate.

Each of the three checks returns `aligned`, `differs` or `unknown` plus the
exact JD line (1-based) and resume line (page + 1-based line) behind it.
`unknown` is the honest default whenever either side gives no clear signal;
nothing is guessed. Where this SPEC is silent, v1 is deliberately conservative:

- **Title**: role nouns (engineer, developer, analyst, ...) must appear on both
  sides. Case, punctuation, company/location suffixes, `Sr.`/`Jr.`, `eng`/
  `dev`, and level suffixes (`II`, `III`, `IV`) are normalized away; equal or
  subset token sets are aligned, otherwise it is `differs`. A two-line title is
  joined when the second line is a short continuation.
- **Seniority**: fixed ladder intern → junior → mid → senior → lead →
  principal (`II`→mid, `III`→senior, `IV`→lead). More than one distinct cue on
  a side is ambiguous → `unknown`.
- **Experience**: JD `3+`, `2-4`, `three`/`four`/... all give a requested
  minimum. A resume's explicit "X years of experience" wins over derived
  dates. Date ranges are merged so months are not double counted; an open
  "present" range ends in December of the latest year the resume itself
  mentions — never the wall clock, so reports stay deterministic. Bare year
  runs (`2013`) are not experience claims. Meeting the minimum is `aligned`
  even when the resume exceeds it.

Alignment is informational only: it is never an input to `score.py`, matched/
missing terms or near misses, and no wording suggests pass/fail.

### Determinism

No randomness, no network, no model inference. The dictionary version, engine
version, and a deterministic report content hash are returned with every report.
The hash is SHA-256 over the full report serialized as canonical JSON: keys
sorted, no whitespace, UTF-8. Only `content_hash` itself and the volatile
`meta.duration_ms` are excluded; every other returned field is included. Two
runs on identical inputs therefore produce byte-identical response bodies apart
from `meta.duration_ms`, and the same hash. The footer line surfaces the
versions and the first 12 hash characters. There is no re-run button.

## 4. Findings

Every finding carries a stable id, severity (`warning` or `info`), title,
detail, exact evidence text with its 1-based page and line, a matching
`location` {page, line}, and one concrete repair sentence in `fix`. No vibes,
no unsupported claims: a detector stays silent whenever the evidence is not
clear. Findings are informational — they never change `score` or `alignment`,
no wording suggests pass/fail, no vendor name appears, and the headline metric
is always "JD term coverage", never an "ATS score".

1. No email detected.
2. No phone detected.
3. Contact information only in a header or footer.
4. Multi-column layout suspected (PDF) or column section breaks (DOCX).
5. Tables present.
6. Text boxes or shapes present.
7. Ambiguous dates ("Summer 2023"), or abbreviated and non-standard date
   formats (for example "Jan '22", "01/22") that a text extractor may misread —
   reported generically, with no vendor names.
8. Non-standard section headings.
9. Decorative glyphs, emoji, arrows, or ligatures.
10. Contact details expressed only as icons or glyphs, with no adjacent text
    label — icon-only contact rows may not survive plain-text extraction.
11. Very long resume (more than 2 pages) — informational, low severity.

Day 7 parts 1–2 implement the evidence-backed subset: `columns_suspected`
(from the existing extraction warning), ambiguous numeric/mixed/two-digit
dates, heading degeneration, `tables_detected`, `text_boxes_detected`,
`header_footer_content`, `contact_only_in_header_footer` and
`icon_only_contact`. Extractors expose only minimal in-memory structural
facts; no document parser object crosses into core. The other list items above
remain unimplemented.

Image-only or no-extractable-text documents are a hard error, not a finding.

Alignment checks are reported under `alignment`, not mixed into the format
findings list.

### Sections detected

Contact, summary, experience, education, skills, projects, certifications. Each
is reported as found or not found, with the heading text that triggered it.

### "What the ATS sees"

A first-class tab showing the plain extracted text with page markers, character
count, extraction method, and warnings (for example "column order suspected on
page 1"). Its caption reads: "Plain-text extraction, the way many parsers read
a file. Real systems differ." A toggle highlights matched terms. Matched spans
are returned as code-point offsets in the extracted text; the frontend converts
via `Array.from` so emoji and other non-BMP characters cannot shift highlights.

### Row order and column order views

The same extraction can be emitted two ways:

- **Row order** — the raw document stream: line-by-line across the page, even
  where columns interleave. This is what a naive text extractor could produce.
- **Column order** — text clustered per detected column, which can recover the
  intended reading order when columns are actually present.

Both are captioned "possible extractor outputs". They show what can go wrong in
plain-text extraction; no claim is made about how any specific system reads a
file. When the two orders differ materially, a layout finding records it and
the interleaved row-order text is the evidence.

Column-order detection (pure `core/layout.py`, PDFs only in v1) is a
conservative two-column heuristic over word boxes: at most two columns; a
gutter that is at least 3% of the page width, carries no word at all, and has
substantial text on both sides (at least 25% of the words and at least 5
lines per side); lines above the first column line that span the gutter or
are anchored on the left are read first as a header, then the left column,
then the right. Every doubt — few words, narrow or crossed gutter,
third-column evidence, header lines that sit only on the right of the
gutter — returns None, and the page keeps the row order only. When a page
has no column order, the result view notes "No column order produced for
this page: no clear two-column layout was detected." — the detector
abstaining, not proof that the page is single-column.

### JD-cleaning transparency

The report includes the JD as pasted and the JD after boilerplate cleaning, so
the score's denominator is auditable.

This view is the ground truth: whenever layout detection is uncertain, the text
order shown here is what the report reasons about.

## 5. API

All endpoints are local. The server binds to `127.0.0.1` only.

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/health` | GET | Version, engine version, dictionary version, limits |
| `/api/analyze` | POST | Multipart file field `resume` and required text form field `job_description`; returns the report |

### File validation

- Check the **file signature**, not just extension or content type. PDF must
  begin with the PDF header; DOCX must be a ZIP (`PK` signature) containing a
  valid OOXML package.
- Cap the **uncompressed size** of a DOCX. Beyond the cap, return `bad_docx`.
- The DOCX page count comes from the `<Pages>` value in `docProps/app.xml` —
  a best-effort hint only, because DOCX has no real pages; if the hint is
  absent, `too_many_pages` cannot fire for DOCX.
- Check the **page count before extracting text**, so an oversized PDF fails
  fast with `too_many_pages`.
- A signature or structure mismatch is rejected even when the extension and
  content type claim otherwise.

### Job description validation

Validation runs after the file checks, so a bad file is reported before a bad
JD:

- At least **200 non-space characters**; otherwise `jd_too_short` (422).
- At most **20,000 characters**; otherwise `jd_too_long` (422).
- A missing field is `invalid_request` (422).

Each error carries one human sentence and never any JD text.

### Report shape

Implemented today (later pipeline days extend it):

- `schema_version`, `engine_version`, `dictionary_version`
- `content_hash`: 64-character lowercase SHA-256 hex string. It covers every
  returned report field except `content_hash` itself and `meta.duration_ms`,
  using canonical JSON (sorted keys, no whitespace, UTF-8).
- `meta`: filename, size_bytes, page_count, method, duration_ms, warnings
- `extracted_text`: pages with page_number, row_text, column_text, char_count,
  method, warnings
- `reading_order`: per page, "column" when the page has column text, else
  "row"
- `sections`: always all seven (contact, summary, experience, education,
  skills, projects, certifications, fixed order), each found or not with the
  exact heading text, page and 1-based line number; "contact" is found when
  an email or phone is detected, with heading text None
- `contact`: email, phone, linkedin — each found or not with value, page and
  line; values appear in the response only, never in logs
- `jd.cleaned.kept[]`: text, start_line (1-based in the pasted JD) and kind
  (requirements, preferred, responsibilities, other)
- `jd.cleaned.removed[]`: text, start_line and reason (equal_opportunity,
  benefits, about_company, how_to_apply)
- `jd.terms[]`: canonical, category, weight, required, occurrences, surface,
  line and context; only kept blocks feed term extraction
- `terms.matched[]`: term (JD surface), canonical form, weight, JD context,
  resume context and resume span (page, line, start_char, end_char, section)
- `terms.missing[]`: term, weight, JD context
- `terms.near_misses[]`: term, found variant, distance, counted = false
- `score`: covered_weight, total_weight, pct, required {covered, total}, other
  {covered, total}, definition, state ("terms" or "no_terms")
- `alignment`: title, seniority, experience — each with status ("aligned",
  "differs" or "unknown"), `jd_evidence` {text, line} and `resume_evidence`
  {text, page, line}; informational, separate from `score`
- `findings[]`: stable `id`, severity (`warning` or `info`), title, detail,
  `evidence` {text, page, line} holding the exact matched text, `location`
  {page, line} and one concrete `fix` sentence; fixed order (severity, page,
  line, id); informational, never a `score` input. Stable ids in this release:
  `columns_suspected`, `ambiguous_date_format_numeric`,
  `ambiguous_date_format_mixed`, `ambiguous_date_format_two_digit`,
  `heading_degeneration_spaced`, `heading_degeneration_creative`,
  `heading_degeneration_missing_experience`,
  `heading_degeneration_missing_education`,
  `heading_degeneration_missing_skills`, `tables_detected`,
  `text_boxes_detected`, `header_footer_content`,
  `contact_only_in_header_footer`, `icon_only_contact`. Titles, details and
  fixes use generic wording: no vendor names, no verdict or pass/fail language,
  and never "ATS score".
- `suggestions[]`: `finding_id` plus one short `text` sentence; at most five,
  one per finding id, in the same order as `findings`. Each is a fixed template
  that names the finding's exact evidence and adds a concrete action beyond
  `fix`. Deterministic (no model, no randomness); informational, never a
  `score`, `alignment` or `findings` input.

**Schema freeze.** The report contract is frozen at v1 and committed as
`tests/fixtures/report.schema.json`, generated from the Pydantic models by
`uv run poe schema`. `web/src/api/types.ts` is generated from that schema by
`uv run poe types`. `uv run poe check` fails on drift in either file. Adding `content_hash` is an
additive v1 change, so `schema_version` stays 1. Any field change requires
regenerating the schema and bumping `schema_version` if it breaks compatibility.

Remaining for later days:

- `verdict`: one-line sentence
- `disclaimers`

### Error codes

| Code | HTTP | When |
| --- | --- | --- |
| `unsupported_type` | 415 | Not PDF or DOCX, or signature does not match |
| `too_large` | 413 | Over 5 MB |
| `too_many_pages` | 422 | Over 10 pages. PDF: the real page count, checked before text extraction. DOCX: the `<Pages>` value in docProps/app.xml — a best-effort hint only, because DOCX has no real pages (flowing content); when the hint is absent it cannot fire |
| `encrypted_pdf` | 422 | Password-protected |
| `no_extractable_text` | 422 | Scanned or empty document |
| `bad_pdf` | 422 | Corrupt or unreadable PDF |
| `bad_docx` | 422 | Malformed DOCX, invalid ZIP/OOXML, or uncompressed size over the cap |
| `jd_too_short` | 422 | JD with fewer than 200 non-space characters (including an empty field) |
| `jd_too_long` | 422 | JD over 20k characters |
| `invalid_request` | 422 | Missing or malformed request fields |

Each error response carries the code and one human sentence. FastAPI's own
request-validation errors are mapped into the same error envelope, so the client
sees one error shape regardless of where validation failed. No document text in
error messages or logs.

### Limits

5 MB per file, 10 pages, 20k characters of JD text, at least 200 non-space JD
characters. `/api/health` reports `max_file_bytes`, `max_pages`,
`max_jd_chars` and `min_jd_chars`.

### Headers

`Cache-Control: no-store` on analyze responses. No `X-Powered-By`.

## 6. Privacy guarantees

**Your resume and job description are never written to disk by this app.**

- Uploads are held in memory (`BytesIO`) for the duration of the request.
- No temp files, no database, no cache directory, no history.
- Python may write `.pyc` files and uv may write its cache. Neither contains
  user content, and the app does not write user content anywhere.
- The running app makes no outbound requests and binds to `127.0.0.1` only.
- Installing dependencies (`uv sync`) and building the frontend (`npm ci`) need
  internet once. Once installed, analysis runs entirely offline.
- Logs contain filename, size, duration, and error codes only — never document
  text, JD text, or contact details.
- No accounts, no telemetry, no third-party scripts. Fonts and all assets are
  bundled locally; CSP is `default-src 'self'`.
- Tests assert the claim: during an analysis, patch socket connect calls to
  raise and assert none occur. A separate trace asserts no user-content files
  are created under the working directory or the temp directory.
- The copy-report action hands the report JSON to the clipboard. That is a user
  action: the app itself still never writes user content to disk.

## 7. What this cannot tell you

> This report has no access to any real ATS and no recruiter judgment. It is
> heuristic keyword coverage, not a guarantee. It cannot tell you how a specific
> employer's system is configured, which keywords that system weights, or
> whether you will be interviewed. Use it to find gaps and parsing risks, not as
> a verdict on your application.

## 8. README outline

The README must state:

- What the tool does, and that v1 targets software/tech roles and English only.
- Requirements: uv at runtime; Node only for rebuilding the frontend.
- Install: `uv sync` (internet required once).
- Build, for developers: `uv run ats-build` (internet required once for
  `npm ci`).
- Run: `uv run ats`.
- Privacy: "Your resume and job description are never written to disk by this
  app." The running app makes no outbound requests and binds to `127.0.0.1`
  only. Python may write `.pyc` files and uv its cache; neither contains user
  content.
- Limits: 5 MB, 10 pages, 20k JD characters.
- How the score is computed, including that required terms count double, and
  that alignment is informational and outside the score.
- What the row-order and column-order views show ("possible extractor outputs")
  and the JD-cleaning diff.
- The determinism footer: engine/dictionary versions and report hash, with
  byte-identical reruns proven by tests.
- What the tool cannot tell you.
- Dev commands: `uv run ats-dev`, `npm run dev`, `uv run poe check`.
