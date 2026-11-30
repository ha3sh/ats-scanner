# ATS Resume Scanner — v1 Architecture

Project: `ats-scanner`. Python package: `ats_scanner` (src layout). Console
scripts: `ats`, `ats-build`, `ats-dev`.

Status: plan of record. Nothing implemented yet.

## Folder tree

```
pyproject.toml                 uv project, runtime + dev dependencies, scripts
README.md
AGENTS.md
opencode.json                  context7 and playwright MCP servers
docs/
  SPEC.md
  ARCHITECTURE.md
  ROADMAP.md
src/
  ats_scanner/
    __main__.py                launcher: bind 127.0.0.1, open browser
    main.py                    FastAPI app, static mount, startup wiring
    api.py                     routes, request validation, error envelope
    config.py                  limits, versions, paths
    tooling.py                 ats-build / ats-dev helpers (npm discovery, steps)
    adapters/
      extract.py               Extractor implementations (pdfplumber, python-docx)
      dictionary_loader.py     loads and validates data/dictionary.json (wiring;
                               core/ does no file I/O)
    core/
      ports.py                 Extractor, TermExtractor, SuggestionProvider
      documents.py             extracted-document model shared with adapters
                               (row-order and column-order text, minimal
                               structural facts)
      layout.py                column-order detection and text-based findings:
                               a pure two-column heuristic over word boxes
                               (None on weak evidence), plus findings over
                               the chosen page text (see SPEC §4)
      structure.py             structure-based findings over minimal facts;
                               no document parser objects enter core
      errors.py                SPEC §5 error codes and AppError (no FastAPI;
                               adapters and core raise it, api translates it)
      sections.py              section and contact detection
      jd.py                    JD cleaning: kept/removed boilerplate blocks
                               (pure; the diff view's ground truth, SPEC §3)
      terms.py                 JD term extraction: maximal munch over the
                               dictionary index, required/preferred weights
      terms.py                 JD cleaning, term extraction, matching
      score.py                 weights and weighted coverage only
      alignment.py             title/seniority and experience alignment
      findings.py              pure Finding model and deterministic ordering;
                               detectors live in layout.py and structure.py
      suggestions.py           suggestion templates
      report.py                Pydantic report models
    data/
      dictionary.json          hand-curated software/tech skills + aliases
    static/                    built frontend, single source of truth (committed)
web/
  index.html
  package.json                 exact-pinned deps; lockfile committed
  tsconfig.json                strict TypeScript
  vite.config.ts               react + tailwind plugins; build.outDir -> ../src/ats_scanner/static
  src/
    main.tsx                   React entry point
    App.tsx                    shell page + /api/health status line
    index.css                  Tailwind entry
    api/types.ts               generated from OpenAPI
    routes/
    components/
tests/
  fixtures/                    synthetic resumes and JDs, no real personal data
  harness.py                   eval harness: fixture -> facts, compared against
                               a `*.expected.json` subset beside each fixture
  update_sample.py             regenerates the golden sample report
  update_schema.py             regenerates the frozen report JSON Schema
  update_types.py              regenerates web/src/api/types.ts from the schema
  test_*.py
```

There is no `web/dist` and no top-level `app/`. The frontend build writes
directly into `src/ats_scanner/static`, which is the only location FastAPI
serves and the only location that is committed. The Vite build empties that
directory first so stale assets cannot accumulate.

## Layers and dependency direction

```
web/ (React, TypeScript, Tailwind, shadcn/ui)
        │  HTTP + JSON
        ▼
src/ats_scanner/api.py  ──────────►  src/ats_scanner/core/  (pure)
        ▲                                 ▲
        │                                 │ implements core/ports.py
src/ats_scanner/main.py (wiring) ──►  adapters/extract.py
        │                                 │
        │                                 └── pdfplumber, python-docx
        └── loads data/dictionary.json once, validates it,
            passes the data into core as an argument
```

- `src/ats_scanner/core/` is pure: no FastAPI, no pdfplumber, no python-docx, no
  I/O of uploaded bytes, no file I/O at all, no network. It operates on
  already-extracted text, the validated dictionary data passed in as an
  argument, and plain data. Pydantic models are allowed because they are the
  contract.
- `src/ats_scanner/adapters/` owns all document parsing. It depends on
  `core/ports.py` and `core/documents.py`, and on third-party parsers, never the
  reverse.
- `src/ats_scanner/main.py` constructs adapters, loads
  `src/ats_scanner/data/dictionary.json` once, validates it with a Pydantic
  model, and injects both into the core pipeline. This is the only place wiring
  lives.
- `src/ats_scanner/api.py` handles transport: multipart, limits, error
  mapping, headers. Error codes and `AppError` live in `core/errors.py` (no
  FastAPI there); this module maps each code to its HTTP status and wraps one
  human sentence in the JSON envelope.
- `web/` knows only the HTTP contract in `web/src/api/types.ts`.
- Frontend stack: React + TypeScript (strict) + Vite, Tailwind, shadcn/ui
  restyled. Versions are exact-pinned in `web/package.json` with
  `package-lock.json` committed; no `^` or `~`. The stack must work with Node
  22.12; if anything needs a newer Node, flag it before changing anything.
A guard test asserts that `core/` imports no HTTP client, no FastAPI, no
pdfplumber, and no python-docx, that a `core` import works without the adapter
modules loaded, and that `core/` performs no file I/O. A required test loads
`src/ats_scanner/data/dictionary.json` and validates it against its Pydantic
model.

## Protocols

All three live in `core/ports.py`. `core/documents.py` defines the
extracted-document model used by the `Extractor` protocol; adapters import it
from core. v1 ships exactly one implementation of each protocol. Adding an LLM
provider later means one adapter plus a config flag — and it would deliberately
break the no-network guarantee, so it must be opt-in and disclosed in the UI.

| Protocol | Input | Output | v1 implementation |
| --- | --- | --- | --- |
| `Extractor` | file bytes, filename, content type | `core/documents.py` model: pages of plain text in **row order** (raw stream) and **column order** (column-clustered), page boundaries, paragraph/block order, layout warnings (columns suspected, tables, text boxes, headers/footers), character count | `adapters/extract.py`: pdfplumber with word coordinates and x-clustering; python-docx including tables, headers/footers, and `w:txbxContent` |
| `TermExtractor` | cleaned JD text, validated dictionary data | weighted, canonicalized terms with JD context spans | `core/terms.py`: rule-based n-grams plus the injected dictionary |
| `SuggestionProvider` | finished report | 3–5 prioritized suggestions tied to finding ids | `core/suggestions.py`: templates driven by findings |

The `Extractor` protocol is the reason `core/` stays free of document libraries.
Everything downstream — sections, terms, score, alignment, checks, the ATS view
— consumes the normalized extracted document, not a PDF or DOCX object.

The future LLM seam is `TermExtractor` or `SuggestionProvider`; the core pipeline
does not change either way. Not built in v1.

## One-command run and build

Runtime, for anyone who clones the repo:

```
uv run ats
```

`uv run` syncs the Python environment (internet required once), then the
launcher:

1. Checks that `src/ats_scanner/static/index.html` exists. If not, it prints the
   exact rebuild command and exits rather than serving a blank page.
2. Binds to `127.0.0.1:8000`, falling back to `8765` if the port is taken.
3. Opens the browser.

Only uv is required at runtime. Node is not, because `src/ats_scanner/static` is
committed.

Build, for development:

```
uv run ats-build
```

This runs `npm ci` (internet required once) and `npm run build` in `web/`. Vite
writes directly to `src/ats_scanner/static` (with `emptyOutDir`). Type
generation is a separate, deliberate step (below), so a stale schema cannot be
rewritten silently during a build. No copy step exists, so there is no second
copy to drift.

Development loop:

```
uv run ats-dev      # FastAPI with reload
npm run dev         # Vite dev server, proxies /api to FastAPI
```

The committed `src/ats_scanner/static` is only produced by `uv run ats-build`.
Nothing else writes to it.

The running app makes no outbound requests. Installing dependencies (`uv sync`)
and building the frontend (`npm ci`) need internet once.

## Type flow: Pydantic to TypeScript

1. Report models live in `core/report.py` (Pydantic). They are the single source
   of truth for the API shape.
2. `uv run poe schema` runs `tests/update_schema.py` and writes the committed
   JSON Schema snapshot at `tests/fixtures/report.schema.json`.
3. `uv run poe types` runs `tests/update_types.py` and writes
   `web/src/api/types.ts` from that schema. The file is committed and starts
   with a "generated, do not edit" header.
4. The frontend imports those types; no hand-maintained duplicate interfaces.
   Exported names stay stable (`AnalysisReport`, `Finding`, `Suggestion`, …).
5. `uv run poe check` runs both generators in `--check` mode, so schema or type
   drift fails CI instead of silently breaking the UI.
6. Fixture report JSON validates against the Pydantic models (the same models
   the schema comes from), so a schema change fails tests too. `jsonschema` is
   deliberately not a dependency.
7. `tests/fixtures/report.sample.json` validates against the report models and is
   the fixture UI work builds against before the pipeline is complete.

Schema changes require bumping `schema_version`. The report also carries
`engine_version` and `dictionary_version`.

## Visual direction

"Paper and ink" document lab — not SaaS gradient.

- Warm paper background (`#F7F5F0`), ink type (`#14130F`), one vermilion accent
  for problems, desaturated teal for found.
- Display serif for the hero and verdict, UI sans for chrome, mono for extracted
  text and terms.
- Hairline rules, generous whitespace, no cards-on-cards, no stock art, no
  sparkles, no gradient mesh.
- Severity conveyed by icon and label, not colour alone.
- Fonts bundled locally (OFL). CSP `default-src 'self'`; zero outbound requests.
- shadcn/ui components are restyled, not used as-is.
- The ring shows the weighted percentage and the caption
  `Required terms: X of Y · Other terms: A of B · required terms count double.`
  It is a coverage indicator, never a badge of approval.
- Motion is minimal (120–180 ms), with `prefers-reduced-motion` respected.
- Keyboard navigable, labeled controls, AA contrast, works at 320 px and 1440 px.

## Implementation notes

- `.gitignore` must explicitly un-ignore `src/ats_scanner/static/`. The directory
  is generated output and is committed so that runtime needs no Node.
- Nothing in `src/ats_scanner/static/` is ever hand-edited. Change the React
  source and rebuild.
- UI wording rule: no vendor names anywhere in the UI; the headline is never
  called an "ATS score" (weighted JD term coverage); the generic word "ATS" is
  allowed only for the product name and the "What the ATS sees" tab, whose
  caption reads "Plain-text extraction, the way many parsers read a file. Real
  systems differ." Row/column views are captioned "possible extractor outputs".
- The dual reading orders (row/column) live in the adapter output model
  (`core/documents.py`); comparing them is a pure-core concern via Pydantic, not
  an adapter behavior.
- The Vite build clears `outDir` before writing. Never run `uv run ats-build`
  while the server is running, or the running app will 404 the assets it was
  serving.
- Upload spooling decision (SPEC §6): Starlette 1.9's `MultiPartParser` rolls a
  file part to a real temp file on disk once it exceeds the class attribute
  `spool_max_size` (default 1 MB), and `Request.form()` does not forward that
  value — the class attribute is the only knob. We set
  `MultiPartParser.spool_max_size` to MAX_FILE_BYTES + a 64 KB multipart
  framing allowance, exactly the cap our body-limit middleware enforces. A
  pure-ASGI `CapBodyMiddleware` rejects any `/api/analyze` body above that
  cap — via the Content-Length header before parsing, and by reading and
  discarding mid-flight for chunked bodies with no Content-Length — so every
  accepted upload is smaller than the spool threshold and stays entirely in
  RAM. A pytest proves it by banning `tempfile.TemporaryFile` and write-mode
  (builtins.open) around a ~2 MB upload. Changing either side alone would
  break the guarantee: the threshold hides the worst case the body cap lets
  through, and the body cap bounds what the threshold must hold.
