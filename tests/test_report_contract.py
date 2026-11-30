"""Report contract freeze: schema and generated TypeScript (ROADMAP Day 8).

The Pydantic report models are the single source of truth. The committed
JSON Schema and `web/src/api/types.ts` are generated snapshots; these tests
fail loudly on drift so the developer regenerates deliberately.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from ats_scanner.core.report import SCHEMA_VERSION, AnalysisReport

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = Path(__file__).resolve().parent / "fixtures" / "report.schema.json"
SAMPLE = Path(__file__).resolve().parent / "fixtures" / "report.sample.json"
TYPES = ROOT / "web" / "src" / "api" / "types.ts"

_REGENERATE_SCHEMA = (
    "The committed report schema is out of date. If the change is deliberate, "
    "regenerate it with `uv run python tests/update_schema.py` and review the diff."
)
_REGENERATE_TYPES = (
    "web/src/api/types.ts is out of date. If the change is deliberate, "
    "regenerate it with `uv run python tests/update_types.py` and review the diff."
)


def test_schema_file_is_current() -> None:
    from update_schema import schema_text

    assert SCHEMA.exists(), f"Missing {SCHEMA}. Run `uv run python tests/update_schema.py`."
    assert SCHEMA.read_text(encoding="utf-8") == schema_text(), _REGENERATE_SCHEMA


def test_schema_version_is_frozen_at_one() -> None:
    assert SCHEMA_VERSION == 1


def test_schema_includes_suggestions_and_findings() -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert "suggestions" in schema["properties"]
    assert "findings" in schema["properties"]
    assert "WarningCode" in schema["$defs"]
    assert "FindingSeverity" in schema["$defs"]


def test_types_file_is_current() -> None:
    from update_types import generate_types

    assert TYPES.exists(), f"Missing {TYPES}. Run `uv run python tests/update_types.py`."
    assert TYPES.read_text(encoding="utf-8") == generate_types(), _REGENERATE_TYPES


def test_types_file_is_marked_as_generated() -> None:
    text = TYPES.read_text(encoding="utf-8")
    assert text.startswith("// Generated")
    assert "do not edit" in text.lower()
    assert "uv run poe types" in text


def test_golden_sample_validates_against_the_report_contract() -> None:
    # jsonschema is not a dependency; the Pydantic models are the same source
    # the committed schema is generated from.
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    try:
        report = AnalysisReport.model_validate(sample)
    except ValidationError as exc:
        pytest.fail(f"{_REGENERATE_SCHEMA}\n\n{exc}")
    assert report.schema_version == 1
    assert report.findings
    assert report.suggestions
