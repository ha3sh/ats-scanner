"""Deterministic report content hash (pure; SPEC §3 and §5).

The hash covers the whole report as returned, excluding only the two volatile
fields `meta.duration_ms` and `content_hash` itself. Canonical JSON — sorted
keys, no whitespace, UTF-8 — gives the same bytes on every run and machine.
"""

import hashlib
import json

from ats_scanner.core.report import AnalysisReport


def report_content_hash(report: AnalysisReport) -> str:
    """Return the SHA-256 hex digest of the report's canonical JSON."""
    payload = report.model_dump(
        mode="json",
        exclude={"content_hash": True, "meta": {"duration_ms": True}},
    )
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()
