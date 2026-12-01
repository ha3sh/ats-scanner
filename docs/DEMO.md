# Demo (2 minutes, synthetic fixtures only)

All files used here are synthetic fixtures in `tests/fixtures/`. No real resume
or job description.

## Setup

```powershell
uv run ats
```

Open the app at the printed `http://127.0.0.1:.../` URL.

## Script

1. **Upload**
   - Resume: `tests/fixtures/resumes/resume_3page_ambiguous_dates.pdf`
   - Job description: paste the contents of `tests/fixtures/jds/jd_structured.txt`
   - Click **Analyze locally**.

2. **Coverage**
   - Point at the JD term coverage headline and the formula:
     `coverage = sum(weight(matched terms)) / sum(weight(all terms))`.
   - Show the exact numerator/denominator and that required terms count double.
   - Point at the term lists: matched and missing terms have evidence; near
     matches, when present, are shown but never counted in coverage.

3. **Alignment (informational)**
   - Point at the Alignment section: title/seniority/experience are reported as
     aligned, differs, or unknown with evidence.
   - Call out that alignment is informational and outside the score — never a
     pass/fail verdict.

4. **Findings and Show in text**
   - Scroll to Format findings. Each finding has severity, exact evidence,
     location, and a concrete fix.
   - Click **Show in text** on a finding. The page scrolls to the extracted text,
     marks the evidence span, and moves focus/announces the target.

5. **Suggestions and copy report**
   - Point at Suggested fixes: deterministic templates tied to finding ids, at
     most five, in finding order.
   - Click **Copy report**. Note the status message; the clipboard contains the
     full report JSON, including resume/JD text.

6. **Footer hash**
   - Point at the footer at the end of results:
     `Engine <engine_version> · dictionary v<dictionary_version> · report <first 12 chars of content_hash>`.
   - Explain it is a deterministic content hash over the report (excluding
     volatile `meta.duration_ms` and the hash itself), so identical inputs
     produce the same report content.
