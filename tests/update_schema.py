"""Regenerate the frozen report JSON Schema (ROADMAP Day 8).

Usage:
    uv run python tests/update_schema.py           # write the schema
    uv run python tests/update_schema.py --check   # fail on drift, no write

The Pydantic models in `core/report.py` are the single source of truth. The
committed schema at `tests/fixtures/report.schema.json` is a snapshot every
consumer can rely on; changing it deliberately means reviewing the diff and
bumping `schema_version` when the change breaks compatibility.
"""

import argparse
import json
from pathlib import Path
from typing import Any

from ats_scanner.core.report import AnalysisReport

SCHEMA = Path(__file__).resolve().parent / "fixtures" / "report.schema.json"


def report_schema() -> dict[str, Any]:
    """The report contract as a JSON Schema document."""
    return AnalysisReport.model_json_schema()


def schema_text() -> str:
    """The exact committed file contents: stable key order, trailing newline."""
    return json.dumps(report_schema(), indent=2, sort_keys=True) + "\n"


def main(check: bool = False) -> int:
    text = schema_text()
    if check:
        if not SCHEMA.exists():
            print(f"Missing {SCHEMA}. Run `uv run python tests/update_schema.py`.")
            return 1
        if SCHEMA.read_text(encoding="utf-8") != text:
            print(
                f"{SCHEMA} is out of date. If the change is deliberate, run "
                "`uv run python tests/update_schema.py` and review the diff."
            )
            return 1
        print(f"{SCHEMA} is current.")
        return 0
    SCHEMA.write_text(text, encoding="utf-8")
    print(f"wrote {SCHEMA}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail on drift, no write")
    raise SystemExit(main(check=parser.parse_args().check))
