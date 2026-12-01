# Product plan

The vision in three sentences: ats-scanner is a local document lab, not a scoring
widget — you see exactly what a plain-text extractor could pull from your file and
why each number in the report exists. Every count is auditable: every term,
finding, and suggestion links to evidence (the exact text span or JD sentence it
came from). It runs entirely on your machine, never writes your resume or job
description to disk, and never presents a made-up number as "the ATS score".

## Non-negotiables

- Runs fully on the user's machine; resume and JD are never written to disk or
  logged.
- Scoring is deterministic and explainable; every result links to evidence.
- The headline metric is never presented as "the ATS score" (see wording rule).
- A local LLM may only be proposed as an opt-in plugin behind a Protocol,
  disclosed in the UI, and off by default.
- Ideas come from other tools, not their code. Licenses noted in the landscape
  research: Resume Matcher (MIT), OpenResume (MIT).

## Wording rule

No vendor names (Workday, Greenhouse, Lever, iCIMS, Ashby, SmartRecruiters, or
any other ATS or tool) anywhere in the UI or in findings. The headline metric is
never called an "ATS score" — it is weighted JD term coverage. The generic word
"ATS" may appear where factual: in the product name and in the "What the ATS
sees" tab. Under that tab, the caption reads:

> Plain-text extraction, the way many parsers read a file. Real systems differ.

The row-order and column-order views are captioned "possible extractor outputs"
and are framed as what a text extractor could produce, never what a specific
system does.

## Tier 1 — one resume + one pasted JD, v1 (~10 working days)

Each day's feature is visible in the UI the same day (vertical slices). Fixtures
and eval-harness work is test-first and grows daily from Day 2. Day 1 is done
(CI green on ubuntu-latest and windows-latest). Days 2 and 3 are done. Day 4 is
done (page/paragraph mapping is folded into Day 6, where evidence spans arrive).
Days 5 and 6 are done. Day 7 is done: backend findings, text-based and
structure-based detectors, and their rendering in the page. Day 8 is done:
deterministic suggestions, evidence navigation, copy-report, the frozen JSON
Schema and generated TypeScript types. Day 9 is done: designed screens for
every error code, plus the keyboard, reduced-motion, responsive and contrast
pass. Day 10 is done: 15 labeled synthetic fixtures have expected subsets and
documented coverage, the socket, no-user-content-file and log-hygiene proofs
pass, the deterministic report hash, golden pin, generated types and results
footer are in place, and the README, release zip script/test, demo notes and
fresh-clone check are complete. All ten days are done.

| Day | Feature | One line | Effort |
| --- | --- | --- | --- |
| 1 (done) | Launcher, shell, health, error envelope, CI | DONE: uv skeleton, deps, poe tasks, pre-commit, guard test, `/api/health`, error envelope, `ats` launcher, minimal frontend shell, CI workflow — CI green on ubuntu-latest and windows-latest (Python 3.12), `uv run poe check` passes | M |
| 2 (done) | Extraction + "What the ATS sees" | In-memory PDF/DOCX extraction with signature/page validation; raw extracted text on screen under the ATS tab; first synthetic fixtures (hand-made, exported from a word processor) — nothing more | M |
| 3 (done) | Paper/ink design tokens + row/column order views | Design tokens (paper `#F7F5F0`, ink, vermilion/teal accents) land no later than Day 3; the page rendered in document row order and column-clustered order, each captioned "possible extractor outputs" | M |
| 4 (done) | Sections & contact + eval harness skeleton | Section/contact visible in the report (page/paragraph mapping folded into Day 6, where evidence spans arrive); eval harness skeleton runs the pipeline over fixtures and compares to expected results; `tests/fixtures/report.sample.json` validates | M |
| 5 (done) | JD-cleaning diff + terms | Required `job_description` on POST /api/analyze (≥200 non-space chars, ≤20k); `pipeline.analyze_jd` returns cleaned blocks + terms and the report carries them; the page shows the JD before/after boilerplate strip with term chips; `dictionary.json` loads and validates | M |
| 6 (done) | Weighted coverage + near-misses + alignment | One matcher over JD and chosen resume text with exact spans; deterministic weighted coverage with exposed numerator/denominator and harness facts; near-misses shown, never counted; title/seniority and experience alignment with evidence as informational findings outside the score; the page shows coverage, term lists and alignment before the JD diff | M |
| 7 (done) | Format findings | Pure finding model, deterministic order, text and structure detectors (columns, dates, headings, tables, text boxes, headers/footers, contact only there, icon-only contact) with exact evidence and one repair sentence, all generic and outside the score; the page shows them as cards with severity, evidence location and a suggested fix | M |
| 8 (done) | Evidence ledger + suggestions + clipboard | Deterministic templates turn each finding into one concrete action on its evidence (one per id, cap 5, finding order) and the report carries `suggestions[]`. "Show in text" scrolls to the chosen page panel and marks the exact span with a focus move and announcement; the page lists suggested fixes linked to their finding cards and copies the full report JSON. The report JSON Schema and `web/src/api/types.ts` are generated, committed and drift-checked by `uv run poe check` | M |
| 9 (done) | Accessibility & polish pass | Designed error screens for every code, skip links, labelled landmarks/sections, visible focus rings, a keyboard-operable file drop zone, 44 px touch targets, reduced-motion-aware scrolling, grids that collapse at 320 px and a wider measure at 1440 px; design tokens are contrast-tested for WCAG AA — the UI has existed every day; this day was the polish pass, not first build | M |
| 10 (done) | Proofs & release | 15 labeled synthetic fixtures with expected subsets; network, no-user-content-file and log-hygiene proofs; deterministic hash with byte-identical rerun test, golden pin, generated types and small footer line (no re-run button); README per SPEC §8, release zip script/test, demo notes, fresh-clone check | M |

## Tier 2 and Tier 3

- **Tier 2 (~10 days after v1):** profile-field simulation ("what the
  extractor could interleave, mapped as structured fields"), layout-fragility
  score with a published formula, dictionary browser, deeper findings — each
  independently shippable and additive to the report schema.
- **Tier 3 (beyond):** local-LLM `SuggestionProvider` adapter (opt-in,
  disclosed, off by default), public evaluation harness, and per-ATS findings
  behind a "labs" toggle worded "community reports, unverified", linking to
  sources — only after the deterministic core is battle-tested.

## Decisions and why

- **Profile-field simulation deferred to Tier 2.** The dual-order view delivers
  the core insight (what extraction can scramble); the simulated structured
  fields are additive value, not the v1 hook.
- **No per-ATS failure tags in Tier 1.** Vendor-internal parsing behavior cannot
  be verified from outside; encoding it as fact risks overclaiming. Revisit in
  Tier 3 behind a labs toggle that labels every item as "community reports,
  unverified" with a source link.
- **No local-LLM stub in Tier 1.** The `TermExtractor`/`SuggestionProvider`
  protocols and the core-purity guard test are already the seam; the plugin
  lands in Tier 3 as a real adapter, not a TODO.
- **No Hypothesis.** Tokenizer/coverage edge cases are enumerable; a
  parametrized test set plus labeled fixtures covers them deterministically
  without a new dev dependency. Revisit in Tier 2 only if a bug slip proves the
  need.
- **Determinism hash as test + footer, not a re-run button.** The guarantee is
  verified in CI and surfaced as a version/hash footer line; a re-run control
  adds UI surface for no added guarantee.

## Locked decisions (user, recorded)

- **DOCX column representation.** Table-cell-aware reading order; section and
  text-box breaks are the column signal. If a DOCX has no tables, text boxes,
  or section columns, show one order with the note "No column order produced
  for this page: no clear two-column layout was detected" instead of two
  identical-looking panels.
- **CI.** GitHub Actions on ubuntu-latest and windows-latest, Python 3.12,
  running `uv run poe check` on push and pull requests; scheduled at the end of
  Day 1.
- **Eval fixtures.** A `*.expected.json` beside each fixture asserts a defined
  subset (section names found, finding ids, coverage numerator/denominator),
  never the whole report. Fixtures are synthetic; hand-made fixtures exported
  from a word processor are preferred over adding a PDF-generation dependency.
  No generator dependency is added unless proposed and explicitly approved.
- **Clipboard export.** JSON only in Tier 1 — the plain Pydantic dump, no
  second serializer.
- **Frontend stack.** React + TypeScript (strict) + Vite, Tailwind,
  shadcn/ui restyled. Versions are not pinned in these docs; the Day 2 prompt
  chooses current stable versions via context7 or the npm registry. Constraint:
  the stack must work with Node 22.12; if anything needs a newer Node, it is
  flagged before changing anything.
