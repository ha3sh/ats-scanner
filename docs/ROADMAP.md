# ATS Resume Scanner — v1 Roadmap

Ten working days. v1 is one resume + one pasted JD, software/tech roles, English,
local only.

Principles: every day's feature is visible in the UI the same day (vertical
slices — the minimal frontend shell lands on Day 1 and every later feature
builds on it; design tokens land no later than Day 3, and Day 9 is an
accessibility/polish pass, not the first UI build).
Tests and fixtures are written test-first: first synthetic fixtures on Day 2,
eval-harness skeleton by Day 4, more fixtures every day, final pass on Day 10.
Wording rule: no vendor names in the UI and the headline is never called an
"ATS score" — see docs/PRODUCT_PLAN.md.

Day 1 is **done**: skeleton and tooling, `/api/health`, error envelope, `ats`
launcher, minimal frontend shell served from `src/ats_scanner/static`, and CI —
green on ubuntu-latest and windows-latest (Python 3.12). Days 2 and 3 are
**done** (extraction, fixtures, tokens, row/column views, sections and
contact). Day 4 is **done** (eval-harness skeleton + golden sample report).
Days 5 and 6 are **done**. Day 7 is **done**: the backend finding contract,
text-based and structure-based detectors are in the report, and the page shows
them as evidence-backed format findings. Day 8 is **done**: suggestions,
evidence navigation, copy-report, the frozen schema and generated TypeScript
types are in place. Day 9 is **done**: every error code has a designed screen,
and the keyboard, reduced-motion, responsive and contrast pass is complete.
Day 10 is **done**: 15 labeled synthetic fixtures have expected subsets and
documented coverage, the socket, no-user-content-file and log-hygiene proofs
pass, the deterministic report hash, golden pin, generated types and results
footer are in place, and the README, release zip script/test, demo notes and
fresh-clone check are complete. All ten days are done.

## Ten days

| Day | Work | Exit criterion |
| --- | --- | --- |
| 1 (done) | Skeleton, tooling, `/api/health` (versions + limits), unified error envelope, the `ats` launcher (bind 127.0.0.1, open browser), minimal frontend shell served from `src/ats_scanner/static`, CI workflow: GitHub Actions running `uv run poe check` on push and PRs | `uv run ats` serves the shell; `/api/health` answers; designed errors render in one envelope; CI green on ubuntu-latest and windows-latest (Python 3.12); `uv run poe check` passes |
| 2 (done) | In-memory PDF/DOCX extraction in `adapters/extract.py`; signature validation, DOCX uncompressed-size cap, page count before text extraction; raw text on screen under the "What the ATS sees" tab (with its caption); first synthetic fixtures (hand-made, exported from a word processor) — nothing more | Upload → raw extracted text on screen; wrong-signature and oversized files rejected with the right codes |
| 3 (done) | Paper/ink design tokens (paper `#F7F5F0`, ink, vermilion/teal); row-order and column-order views, each captioned "possible extractor outputs"; sections and contact parsing | Two orders render side by side from the same file; sections/contact correct on fixtures; tokens applied app-wide |
| 4 (done) | Eval-harness skeleton (fixtures → pipeline → expected results, one `*.expected.json` beside each fixture asserting a defined subset — section names found, finding ids, coverage numerator/denominator — never the whole report); page/paragraph mapping is folded into Day 6, where evidence spans arrive; `tests/fixtures/report.sample.json` validated against the Pydantic report models | Harness runs and fails loudly on fixture changes; sample report validates, so the UI can keep building against it |
| 5 (done) | JD-cleaning diff view (before/after boilerplate strip); term extraction; tech dictionary at `src/ats_scanner/data/dictionary.json` with load-and-validate test. `job_description` is required on POST /api/analyze (≥200 non-space chars, ≤20k), `pipeline.analyze_jd` returns the cleaned blocks and terms, the report carries them, and the page shows the Kept/Removed blocks and term chips | JD validation tests pass, terms sane on fixtures, dictionary test passes; the JD diff renders |
| 6 (done) | Matching, spans, near-miss (shown, never counted), weighted coverage in `core/score.py`; title/seniority and experience alignment in `core/alignment.py` as informational-only. One matcher for JD and resume, exact spans, conservative near misses, exact numerator/denominator and harness facts, evidence-backed alignment statuses, and the UI: coverage headline/definition/term lists plus the separate alignment rows, shown before the JD diff | Deterministic coverage and alignment tests pass; alignment renders separately and never affects `score` |
| 7 (done) | Layout heuristics and format findings — all generic, evidence + fix, no vendor names. Text-based detectors (columns from the existing warning, ambiguous dates, heading degeneration) and structure-based detectors (tables, text boxes, headers/footers, contact only there, icon-only contact), with minimal extractor facts and harness fixtures; the page renders them after alignment and before the JD diff | Deterministic findings with exact evidence/location, clean fixtures silent, score unchanged, `uv run poe check` and frontend typecheck pass; the findings section renders all states |
| 8 (done) | Evidence ledger with click-to-highlight spans; deterministic suggestion templates in `core/suggestions.py` (one per finding id, cap 5 in finding order); copy-report action; schema freeze; TypeScript type generation | Matched terms, findings and alignment evidence scroll to a marked span with a focus move and announcement; suggestions and copy-report render with their empty/status states; the committed JSON Schema and generated `types.ts` are drift-checked by `uv run poe check` |
| 9 (done) | Accessibility, responsive, error screens pass: keyboard-only, reduced motion, 320 px and 1440 px, all designed error states | Skip links, labelled landmarks and sections, visible focus, a keyboard-operable file drop zone and 44 px touch targets; reduced-motion scrolls use `behavior: "auto"`; tokens pass a WCAG AA contrast test; every error code has a designed screen guarded by Python tests |
| 10 (done) | Final fixture pass (12–15 labeled synthetic cases through the harness), privacy proofs, determinism test + footer line, README per SPEC §8, release zip, demo | 15 documented synthetic fixtures with expected subsets, privacy proofs, deterministic hash with pinned golden sample and footer, README per SPEC §8, release zip script/test, demo notes and fresh-clone check |

## Cut if behind

In order, from the least damaging:

1. Near-miss matches.
2. Click-to-highlight in the evidence ledger.
3. Experience-years estimate.
4. DOCX column detection (row/column redundancy on DOCX).
5. Second display font.

Extraction quality and the results screen must not slip. Days 8–10 have no
buffer; the eval-harness skeleton (Day 4) and CI (Day 2) are hard requirements,
not cuts.

## Risks

- **PDF layout variance.** Worst risk. Treat column detection as "suspected";
  always show the extracted text as ground truth, and frame row/column views as
  "possible extractor outputs" — never as what any real system does.
- **Dictionary gaps.** Show uncovered JD terms; keep `dictionary.json`
  inspectable and versioned. Scope is software/tech, so non-tech JDs will score
  poorly; that is a stated limitation, not a bug.
- **Fidelity creep.** No UI claim of reproducing any vendor's parsing; the
  wording rule exists to keep this honest.
- **UI polish time.** The design work is real work, not decoration. Cut from the
  list above before cutting polish.
