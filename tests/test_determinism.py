"""Deterministic report content hash (ROADMAP Day 10 part 2).

The hash covers the full report as returned, apart from the two volatile
fields `content_hash` itself and `meta.duration_ms`. Canonical JSON (sorted
keys, no whitespace, UTF-8) makes it stable across runs and machines.
"""

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from ats_scanner.adapters.dictionary_loader import load_dictionary
from ats_scanner.adapters.extract import SignatureRoutedExtractor
from ats_scanner.api import create_app
from ats_scanner.core.determinism import report_content_hash
from ats_scanner.core.dictionary import build_index
from ats_scanner.core.report import AnalysisReport

RESUME = Path(__file__).resolve().parent / "fixtures" / "resumes" / "resume_sidebar.pdf"
JD = Path(__file__).resolve().parent / "fixtures" / "jds" / "jd_structured.txt"
JD_TEXT = JD.read_text(encoding="utf-8")
_DURATION = re.compile(rb'"duration_ms":\d+')


def post_analyze(job_description: str) -> tuple[bytes, dict[str, Any]]:
    client = TestClient(create_app(SignatureRoutedExtractor(), build_index(load_dictionary())))
    response = client.post(
        "/api/analyze",
        files={"resume": ("resume_sidebar.pdf", RESUME.read_bytes(), "application/pdf")},
        data={"job_description": job_description},
    )
    assert response.status_code == 200, response.text
    report: dict[str, Any] = response.json()
    return response.content, report


def without_duration(body: bytes) -> bytes:
    """The response body with only the volatile duration field normalised."""
    normalised, count = _DURATION.subn(b'"duration_ms":0', body)
    assert count == 1
    return normalised


def canonical_hash(report: dict[str, Any]) -> str:
    """Recompute the hash independently from the response JSON."""
    payload = copy.deepcopy(report)
    payload.pop("content_hash", None)
    payload["meta"].pop("duration_ms", None)
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def test_identical_inputs_are_byte_identical_apart_from_duration() -> None:
    first_body, first = post_analyze(JD_TEXT)
    second_body, second = post_analyze(JD_TEXT)
    assert without_duration(first_body) == without_duration(second_body)
    assert first["content_hash"] == second["content_hash"]


def test_one_changed_jd_character_changes_the_hash() -> None:
    replacement = "X" if not JD_TEXT.startswith("X") else "Y"
    changed_jd = replacement + JD_TEXT[1:]
    assert changed_jd != JD_TEXT
    _, original = post_analyze(JD_TEXT)
    _, changed = post_analyze(changed_jd)
    assert changed["content_hash"] != original["content_hash"]


def test_duration_does_not_change_the_hash() -> None:
    _, report = post_analyze(JD_TEXT)
    other = copy.deepcopy(report)
    other["meta"]["duration_ms"] = report["meta"]["duration_ms"] + 1234
    assert report_content_hash(AnalysisReport.model_validate(other)) == report["content_hash"]
    assert canonical_hash(other) == report["content_hash"]


def test_hash_is_lowercase_sha256_hex() -> None:
    _, report = post_analyze(JD_TEXT)
    assert re.fullmatch(r"[0-9a-f]{64}", report["content_hash"]) is not None


def test_hash_is_computed_over_the_report_as_returned() -> None:
    _, report = post_analyze(JD_TEXT)
    assert report["content_hash"] == canonical_hash(report)
