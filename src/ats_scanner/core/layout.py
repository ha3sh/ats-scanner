"""Column-order detection for one page of text (pure core; SPEC §4).

No pdfplumber here and no I/O: the caller (the PDF adapter) reduces a page
to frozen WordBox values (text, x0, x1, top, bottom) plus the page width,
and this module decides how the text is best read, or abstains.

v1 heuristic — deliberately conservative, "never guess", every doubt
returns None:

- At most two columns.
- A gutter is a vertical band at least 3% of the page width
  (MIN_GUTTER_FRACTION) that contains no word at all (checked word by
  word, so the rows of the two columns may share a baseline), and that
  starts after 5% of the page width and ends before 95% (MIN_SIDE_
  FRACTION), so there is genuinely text on both sides.
- Substantial text on both sides: each side holds at least 25% of the
  page's words (MIN_SIDE_WORD_FRACTION) and at least MIN_SIDE_LINES
  separate column lines.
- Fewer than MIN_WORDS words on the page: no verdict at all.
- Header: the lines above the topmost column line. Each qualifies when it
  spans the gutter (extends past both edges) or is anchored on the left
  (starts left of the gutter's right edge). A line that sits only on the
  right side of the gutter cannot be placed with confidence and makes the
  answer None. Reads first, then the left column top to bottom, then the
  right.
- Ragged overlap — any non-header word whose span crosses the gutter — is
  impossible inside a real gutter, so crossing words disqualify it. A
  qualifying second gutter inside either side would mean three or more
  columns: None.

Either the evidence is strong enough to reorder the text, or the answer
is None and the row order stays the only view.
"""

import re
from collections.abc import Callable, Sequence
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict

from ats_scanner.core.documents import ExtractionWarning, WarningCode
from ats_scanner.core.findings import (
    Finding,
    FindingEvidence,
    FindingLocation,
    FindingSeverity,
    sort_findings,
)
from ats_scanner.core.match import ResumeMatch
from ats_scanner.core.report import SectionFinding, SectionName
from ats_scanner.core.sections import SECTION_ALIASES, is_heading, normalize_heading

MIN_WORDS = 12
MIN_GUTTER_FRACTION = 0.03
MIN_SIDE_FRACTION = 0.05
MIN_SIDE_WORD_FRACTION = 0.25
MIN_SIDE_LINES = 5
MAX_HEADER_LINES = 4
SUB_GUTTER_CHECK_DEPTH = 2


class WordBox(BaseModel):
    """One word's bounding box, in PDF top-down coordinates."""

    model_config = ConfigDict(frozen=True)

    text: str
    x0: float
    x1: float
    top: float
    bottom: float


class _Line(NamedTuple):
    """A visual line: its words in x order, plus the line bounding box."""

    words: tuple[WordBox, ...]
    x0: float
    x1: float
    top: float


class _Gutter(NamedTuple):
    """A qualifying vertical whitespace band between two columns."""

    x0: float
    x1: float


def column_order(words: Sequence[WordBox], page_width: float) -> str | None:
    """Column-order text for one page, or None when the layout is not
    convincingly columnar.

    Every doubt returns None: few words, no, narrow, or crossed gutter,
    header lines that sit only on the right of the gutter, or more than
    two columns. Text is never reordered on weak evidence.
    """
    if page_width <= 0 or len(words) < MIN_WORDS:
        return None
    lines = _lines(words)
    for header_count in range(min(MAX_HEADER_LINES, len(lines) - 1) + 1):
        header, body = lines[:header_count], lines[header_count:]
        gutter = _best_gutter(body, page_width, SUB_GUTTER_CHECK_DEPTH)
        if gutter is None:
            continue
        body_words = [word for line in body for word in line.words]
        left_words = _side_words(body_words, gutter.x0, right=False)
        right_words = _side_words(body_words, gutter.x1, right=True)
        left_lines = _lines(left_words)
        if not left_lines:
            continue
        # The header is every line above the first column line (the top of
        # the left column, which is read first). It must be exactly the
        # prefix dropped above, and each of its lines must span the gutter
        # or be anchored on the left — x0 left of the gutter's right edge.
        # A right-only line above the columns is evidence we cannot place:
        # None, never a guess.
        columns_top = left_lines[0].top
        if any(line.top < columns_top for line in body):
            continue
        if not all(line.x0 < gutter.x1 for line in header):
            continue
        return _compose(lines[:header_count], left_words, right_words)
    return None


def _lines(words: Sequence[WordBox]) -> list[_Line]:
    """Cluster words into visual lines by vertical centre overlap."""
    ordered = sorted(words, key=(lambda box: (box.top, box.x0)))
    groups: list[list[WordBox]] = []
    for box in ordered:
        if groups:
            anchor = groups[-1][-1]
            half = min(box.bottom - box.top, anchor.bottom - anchor.top) / 2
            mid_a = (box.top + box.bottom) / 2
            mid_b = (anchor.top + anchor.bottom) / 2
            if abs(mid_a - mid_b) <= half:
                groups[-1].append(box)
                continue
        groups.append([box])
    return [
        _Line(
            words=tuple(sorted(group, key=(lambda box: box.x0))),
            x0=min(box.x0 for box in group),
            x1=max(box.x1 for box in group),
            top=min(box.top for box in group),
        )
        for group in groups
    ]


def _best_gutter(
    lines: Sequence[_Line],
    page_width: float,
    depth: int,
) -> _Gutter | None:
    """The widest qualifying gutter between two column word sets, or None.

    A gutter qualifies when it is wide enough and interior, the words on
    each side meet both thresholds, and (for depth > 0) neither side
    itself contains a qualifying gutter — three or more columns, so no
    two-column reading is offered.
    """
    body_words = [word for line in lines for word in line.words]
    candidates = _gaps(body_words)
    best: _Gutter | None = None
    best_width = 0.0
    for gutter in candidates:
        if not _wide_enough(gutter, page_width):
            continue
        if not _sides_substantial(body_words, gutter, page_width, depth):
            continue
        if gutter.x1 - gutter.x0 > best_width:
            best, best_width = gutter, gutter.x1 - gutter.x0
    return best


def _gaps(words: Sequence[WordBox]) -> list[_Gutter]:
    """Empty vertical bands between the merged word x-spans."""
    merged = _merged_spans(words)
    return [
        _Gutter(x0=merged[index][1], x1=merged[index + 1][0]) for index in range(len(merged) - 1)
    ]


def _wide_enough(gutter: _Gutter, page_width: float) -> bool:
    width = gutter.x1 - gutter.x0
    return (
        width >= MIN_GUTTER_FRACTION * page_width
        and gutter.x0 >= MIN_SIDE_FRACTION * page_width
        and gutter.x1 <= (1 - MIN_SIDE_FRACTION) * page_width
    )


def _side_words(words: Sequence[WordBox], edge: float, right: bool) -> list[WordBox]:
    """Words sitting entirely on one side of an x edge."""
    if right:
        return [word for word in words if word.x0 >= edge]
    return [word for word in words if word.x1 <= edge]


def _sides_substantial(
    body_words: Sequence[WordBox],
    gutter: _Gutter,
    page_width: float,
    depth: int,
) -> bool:
    """Both sides hold enough words and enough separate column lines, and
    neither side hides a second qualifying gutter (> two columns)."""
    if not body_words:
        return False
    for right in (False, True):
        edge = gutter.x1 if right else gutter.x0
        side = _side_words(body_words, edge, right=right)
        if len(side) < MIN_SIDE_WORD_FRACTION * len(body_words):
            return False
        if len(_lines(side)) < MIN_SIDE_LINES:
            return False
        if depth > 0 and len(_gaps(side)) > 0 and _best_gutter(_lines(side), page_width, depth - 1):
            return False
    return True


def _merged_spans(words: Sequence[WordBox]) -> list[list[float]]:
    """Union of word x-spans, merged: [start, end] per covered run."""
    spans = sorted((word.x0, word.x1) for word in words)
    merged: list[list[float]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def _compose(
    header: Sequence[_Line],
    left_words: Sequence[WordBox],
    right_words: Sequence[WordBox],
) -> str:
    """Header block, then left column lines, then right column lines.

    Column lines are re-clustered from the side's words only, so a visual
    row shared by the two columns splits into one left and one right line.
    """
    blocks: list[list[_Line]] = [
        list(header) if header else [],
        _lines(left_words),
        _lines(right_words),
    ]
    text_blocks = []
    for block in blocks:
        if not block:
            continue
        text_blocks.append("\n".join(" ".join(word.text for word in line.words) for line in block))
    return "\n\n".join(text_blocks)


# --- text-based findings (Day 7 part 1) --------------------------------------
# These detectors never re-run a layout heuristic: columns_suspected is derived
# from the extraction warning. The rest require an explicit text cue, so the
# absence of a cue means silence, not a guess.


class _TextLine(NamedTuple):
    text: str
    page: int
    line: int


_MONTH_WORDS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
_AMBIGUOUS_NUMERIC = re.compile(
    r"(?<!\d)(?P<value>(?:0?[1-9]|1[0-2])/(?:0?[1-9]|1[0-2])/(?:19|20)\d{2})(?!\d)"
)
_MONTH_YEAR = re.compile(
    rf"(?<!\w)(?P<value>(?:{_MONTH_WORDS})[a-z]*\.?\s+(?:\d{{1,2}},?\s+)?"
    r"(?:19|20)\d{2})(?!\d)",
    re.IGNORECASE,
)
_NUMERIC_MONTH_YEAR = re.compile(r"(?<!\d)(?P<value>(?:0?[1-9]|1[0-2])/(?:19|20)\d{2})(?!\d)")
_TWO_DIGIT_NUMERIC = re.compile(r"(?<!\d)(?P<value>\d{1,2}/\d{1,2}/\d{2})(?!\d)")
_TWO_DIGIT_MONTH = re.compile(
    rf"(?<!\w)(?P<value>(?:{_MONTH_WORDS})[a-z]*\.?\s+'?\d{{2}})(?!\d)",
    re.IGNORECASE,
)

_ALL_ALIASES = {alias: name for name, aliases in SECTION_ALIASES.items() for alias in aliases}
_CREATIVE_ALIASES = {
    "where i've been": SectionName.EXPERIENCE,
    "what i've done": SectionName.EXPERIENCE,
    "work i've done": SectionName.EXPERIENCE,
    "where i studied": SectionName.EDUCATION,
    "things i know": SectionName.SKILLS,
    "my toolkit": SectionName.SKILLS,
}
_SKILLS_CUE = re.compile(
    r"^(?:languages|technologies|tools|frameworks|databases|platforms|libraries)\s*:",
    re.IGNORECASE,
)
_EDUCATION_CUE = re.compile(
    r"\b(?:bachelor\s+(?:of|in)|master\s+(?:of|in)|b\.s\.?c\.?|m\.s\.?c\.?"
    r"|b\.tech|m\.tech|b\.e\.?|ph\.?d\.?|university|college|institute)(?!\w)",
    re.IGNORECASE,
)
_ROLE_NOUNS = frozenset(
    {
        "engineer",
        "developer",
        "architect",
        "analyst",
        "scientist",
        "manager",
        "designer",
        "consultant",
        "administrator",
        "specialist",
    }
)
_DATE_RANGE_CUE = re.compile(
    r"(?:19|20)\d{2}\s*(?:-|–|—|to)\s*(?:(?:19|20)\d{2}|present|current|now)",
    re.IGNORECASE,
)


def find_layout_findings(
    warnings: Sequence[ExtractionWarning],
    chosen: Sequence[str],
    sections: Sequence[SectionFinding],
    matches: Sequence[ResumeMatch],
) -> tuple[Finding, ...]:
    """Text-based findings over the chosen reading order; never a score input."""
    lines = _text_lines(chosen)
    findings: list[Finding] = []
    columns = _columns_finding(warnings, lines)
    if columns is not None:
        findings.append(columns)
    findings.extend(_ambiguous_findings(lines))
    findings.extend(_heading_findings(lines, sections, matches))
    return sort_findings(findings)


def _text_lines(chosen: Sequence[str]) -> tuple[_TextLine, ...]:
    return tuple(
        _TextLine(raw.strip(), page_number, line_number)
        for page_number, page_text in enumerate(chosen, start=1)
        for line_number, raw in enumerate(page_text.splitlines(), start=1)
        if raw.strip()
    )


def _finding(
    finding_id: str,
    title: str,
    detail: str,
    line: _TextLine,
    *,
    fix: str,
    text: str | None = None,
) -> Finding:
    evidence_text = line.text if text is None else text
    return Finding(
        id=finding_id,
        severity=FindingSeverity.WARNING,
        title=title,
        detail=detail,
        evidence=FindingEvidence(text=evidence_text, page=line.page, line=line.line),
        location=FindingLocation(page=line.page, line=line.line),
        fix=fix,
    )


def _columns_finding(
    warnings: Sequence[ExtractionWarning], lines: Sequence[_TextLine]
) -> Finding | None:
    """Reuse the extraction warning; pick a resume line as evidence."""
    reported = [warning for warning in warnings if warning.code is WarningCode.COLUMNS_SUSPECTED]
    if not reported:
        return None
    page = reported[0].page or 1
    line = next((candidate for candidate in lines if candidate.page == page), None)
    if line is None:
        return None
    return _finding(
        "columns_suspected",
        "Two-column layout suspected",
        "Column order was re-read because two columns were suspected; the "
        "extracted stream may interleave sidebar and main text.",
        line,
        fix="Use one clear reading order and keep sidebars visually separate from the main text.",
    )


def _ambiguous_findings(lines: Sequence[_TextLine]) -> list[Finding]:
    findings: list[Finding] = []
    ambiguous = _first_match(lines, _AMBIGUOUS_NUMERIC)
    if ambiguous is not None:
        line, value = ambiguous
        findings.append(
            _finding(
                "ambiguous_date_format_numeric",
                "Ambiguous numeric date",
                f"Both parts of {value} can be a month, so day and month cannot be told apart.",
                line,
                text=value,
                fix="Write it as a month name plus day and year, such as 'March 4, 2021'.",
            )
        )

    named = _first_match(lines, _MONTH_YEAR)
    numeric = _first_match(lines, _NUMERIC_MONTH_YEAR)
    if named is not None and numeric is not None:
        line, value = numeric
        findings.append(
            _finding(
                "ambiguous_date_format_mixed",
                "Mixed date formats",
                "Month names and numeric months are mixed, so the resume gives "
                "two different date styles.",
                line,
                text=value,
                fix="Use one date style throughout, such as 'Jan 2020' or '01/2020'.",
            )
        )

    short_year = _first_match_any(lines, (_TWO_DIGIT_MONTH, _TWO_DIGIT_NUMERIC))
    if short_year is not None:
        line, value = short_year
        findings.append(
            _finding(
                "ambiguous_date_format_two_digit",
                "Two-digit year",
                f"The year in {value} is abbreviated, so the century is not explicit.",
                line,
                text=value,
                fix="Write the full four-digit year, for example 'Jan 2022'.",
            )
        )
    return findings


def _first_match(
    lines: Sequence[_TextLine], pattern: re.Pattern[str]
) -> tuple[_TextLine, str] | None:
    for line in lines:
        match = pattern.search(line.text)
        if match is not None:
            return line, match.group("value")
    return None


def _first_match_any(
    lines: Sequence[_TextLine], patterns: Sequence[re.Pattern[str]]
) -> tuple[_TextLine, str] | None:
    for line in lines:
        matches = [
            match
            for match in (pattern.search(line.text) for pattern in patterns)
            if match is not None
        ]
        if matches:
            first = min(matches, key=lambda match: match.start())
            return line, first.group("value")
    return None


def _heading_findings(
    lines: Sequence[_TextLine],
    sections: Sequence[SectionFinding],
    matches: Sequence[ResumeMatch],
) -> list[Finding]:
    findings: list[Finding] = []
    for line in lines:
        spaced = _spaced_heading(line)
        if spaced is not None:
            findings.append(spaced)
        creative = _creative_heading(line)
        if creative is not None:
            findings.append(creative)
    findings.extend(_missing_headings(lines, sections, matches))
    return findings


def _spaced_heading(line: _TextLine) -> Finding | None:
    tokens = line.text.strip().rstrip(":").split()
    if len(tokens) < 3 or not all(len(token) == 1 and token.isalpha() for token in tokens):
        return None
    name = _ALL_ALIASES.get("".join(tokens).lower())
    if name is None:
        return None
    return _finding(
        "heading_degeneration_spaced",
        "Section heading uses spaced letters",
        f"The heading '{line.text}' is only recognizable as '{name.value}' "
        "after spaces are removed.",
        line,
        fix=f"Write the heading as plain text, such as '{name.value.title()}'.",
    )


def _creative_heading(line: _TextLine) -> Finding | None:
    if not is_heading(line.text):
        return None
    normalized = normalize_heading(line.text).replace("\u2019", "'")
    name = _CREATIVE_ALIASES.get(normalized)
    if name is None:
        return None
    return _finding(
        "heading_degeneration_creative",
        "Creative section heading",
        f"The heading '{line.text}' stands in for the standard '{name.value}' section.",
        line,
        fix=f"Use the plain heading '{name.value.title()}' so the section is recognized consistently.",
    )


def _missing_headings(
    lines: Sequence[_TextLine],
    sections: Sequence[SectionFinding],
    matches: Sequence[ResumeMatch],
) -> list[Finding]:
    found = {finding.name for finding in sections if finding.found}
    findings: list[Finding] = []
    if SectionName.SKILLS not in found:
        line = _first_line(lines, lambda text: _SKILLS_CUE.match(text) is not None)
        if line is not None and _has_skill_term(line, matches):
            findings.append(
                _finding(
                    "heading_degeneration_missing_skills",
                    "Missing standard skills heading",
                    "Skill content appears on this line, but no standard skills heading was found.",
                    line,
                    fix="Add a plain 'Skills' heading above the skill list.",
                )
            )
    if SectionName.EDUCATION not in found:
        line = _first_line(lines, lambda text: _EDUCATION_CUE.search(text) is not None)
        if line is not None:
            findings.append(
                _finding(
                    "heading_degeneration_missing_education",
                    "Missing standard education heading",
                    "Degree content appears on this line, but no standard education heading was found.",
                    line,
                    fix="Add a plain 'Education' heading above the degree and school lines.",
                )
            )
    if SectionName.EXPERIENCE not in found:
        line = _experience_content_line(lines)
        if line is not None:
            findings.append(
                _finding(
                    "heading_degeneration_missing_experience",
                    "Missing standard experience heading",
                    "Role and date content appears here, but no standard experience heading was found.",
                    line,
                    fix="Add a plain 'Experience' heading above the role and date lines.",
                )
            )
    return findings


def _has_skill_term(line: _TextLine, matches: Sequence[ResumeMatch]) -> bool:
    """True when the dictionary matcher found a skill term on this exact line."""
    return any(match.page == line.page and match.line == line.line for match in matches)


def _first_line(lines: Sequence[_TextLine], matches: Callable[[str], bool]) -> _TextLine | None:
    for line in lines:
        if matches(line.text):
            return line
    return None


def _experience_content_line(lines: Sequence[_TextLine]) -> _TextLine | None:
    for index, line in enumerate(lines):
        words = set(re.findall(r"[a-z]+", line.text.lower()))
        if not words & _ROLE_NOUNS:
            continue
        if re.search(r",|\bat\b", line.text, re.IGNORECASE) is None:
            continue
        if any(
            _DATE_RANGE_CUE.search(next_line.text) for next_line in lines[index + 1 : index + 3]
        ):
            return line
    return None
