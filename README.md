# ats-scanner

Local resume scanner for software and tech roles. It compares a resume against a
job description on your machine and reports JD term coverage, informational
alignment checks, and evidence-backed format findings. v1 targets
software/tech roles and English only.

The headline metric is **JD term coverage** — weighted keyword coverage, not a
score from any real applicant tracking system. The tool has no access to any
real ATS and makes no vendor-specific claims.

## Privacy

**Your resume and job description are never written to disk by this app.** The
running app makes no outbound requests and binds to `127.0.0.1` only. Python may
write `.pyc` files and uv its cache; neither contains user content.

These guarantees are backed by tests: a socket patch proves no outbound network
during import, startup, and a full analyze request; no-user-content-file tests
prove analysis writes no files containing resume/JD text; log-hygiene tests
prove logs carry metadata only (filename, size, duration, error codes), never
document text. Every report also carries a deterministic content hash so two
identical runs produce the same report content.

## Requirements

- [uv](https://docs.astral.sh/uv/) at runtime (Python 3.12, installed by uv if
  missing).
- Node 22.12+ only for rebuilding the frontend (`npm ci` / `npm run build`).
  Node is not required to run the app from a release or a clone that already has
  built static assets.

## Install

```powershell
uv sync
```

Internet is required once to install dependencies. Once installed, analysis runs
entirely offline.

## Build (developers)

The frontend build writes `src/ats_scanner/static/`; never run it while the
server is running.

```powershell
uv run ats-build
```

Internet is required once for `npm ci`.

## Run

```powershell
uv run ats
```

The launcher binds to `127.0.0.1:8000` (or `8765` if 8000 is taken), opens a
browser, and serves the app locally.

## Limits

- Resume file: 5 MB max, 10 pages max.
- Job description: 200 to 20,000 non-space/total characters as validated by the
  API (at least 200 non-space characters; at most 20,000 characters).

## How to read the report

- **JD term coverage** is the headline: `coverage = sum(weight(matched terms)) / sum(weight(all terms))`. Required terms count double. The report shows the
  exact covered and total weights, not just a percentage.
- **Near matches** are shown for review but never counted in coverage.
- **Alignment** (title, seniority, experience) is informational and outside the
  score. It is never a pass/fail verdict.
- **Format findings** are evidence-backed notes with a concrete fix. They are
  informational and never change the score.
- **What the ATS sees** shows plain-text extraction in row order and column
  order, each captioned as a possible extractor output. Real systems differ.
- **JD diff** shows which JD blocks were kept or removed before term extraction.
- **Footer** shows engine version, dictionary version, and the first 12
  characters of the deterministic report content hash. Byte-identical reruns on
  the same inputs are proven by tests.

## What this tool does not do

- It does not produce a real ATS score and does not claim to match any vendor.
- It does not know how a specific employer's system is configured.
- It does not make recruiter judgments, guarantee interviews, or give a
  pass/fail verdict.
- Alignment and findings are informational; they do not affect JD term coverage.

## Fixtures

Synthetic test fixtures are documented in [`tests/fixtures/README.md`](tests/fixtures/README.md).
They contain no real personal data.

## Dev commands

```powershell
uv run ats-dev      # FastAPI with reload
npm run dev         # Vite dev server in web/, proxies /api to 127.0.0.1:8000
uv run poe check    # lint + typecheck + schema/types drift + tests
uv run poe format   # ruff format
uv run poe schema   # regenerate tests/fixtures/report.schema.json
uv run poe types    # regenerate web/src/api/types.ts
uv run ats-build    # build frontend into src/ats_scanner/static/
```

## What this cannot tell you

> This report has no access to any real ATS and no recruiter judgment. It is
> heuristic keyword coverage, not a guarantee. It cannot tell you how a specific
> employer's system is configured, which keywords that system weights, or
> whether you will be interviewed. Use it to find gaps and parsing risks, not as
> a verdict on your application.
