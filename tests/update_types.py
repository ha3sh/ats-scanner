"""Generate `web/src/api/types.ts` from the frozen report schema (Day 8).

Usage:
    uv run python tests/update_types.py           # write the types
    uv run python tests/update_types.py --check   # fail on drift, no write

The report types come from `tests/fixtures/report.schema.json`, which is
generated from the Pydantic models by `tests/update_schema.py`. The two HTTP
shapes outside the report (ErrorEnvelope, Health) are fixed because they are
not report models. Exported names are stable: the web app imports them.
"""

import argparse
import json
from pathlib import Path
from typing import Any

from update_schema import SCHEMA

TYPES = Path(__file__).resolve().parent.parent / "web" / "src" / "api" / "types.ts"

HEADER = """// Generated from tests/fixtures/report.schema.json by `uv run poe types`.
// Do not edit by hand: change the Pydantic models, regenerate the schema, then
// regenerate this file. The non-report HTTP shapes at the end are fixed."""

_TS_NAMES = {"WarningCode": "ExtractionWarningCode"}

_TAIL = """
export type ErrorEnvelope = {
  code: string;
  message: string;
};

export type Health = {
  version: string;
  engine_version: string;
  dictionary_version: number;
  limits: {
    max_file_bytes: number;
    max_pages: number;
    max_jd_chars: number;
    min_jd_chars: number;
  };
};
"""


def _name(schema_name: str) -> str:
    return _TS_NAMES.get(schema_name, schema_name)


def _ref(schema: dict[str, Any]) -> str:
    prefix = "#/$defs/"
    ref = schema["$ref"]
    if not ref.startswith(prefix):
        raise ValueError(f"unsupported $ref {ref}")
    return _name(ref[len(prefix) :])


def _literal(value: object) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    return json.dumps(value)


def _union(values: list[object]) -> str:
    return " | ".join(_literal(value) for value in values)


def _ts_type(schema: dict[str, Any]) -> str:
    if "$ref" in schema:
        return _ref(schema)
    if "const" in schema:
        return _literal(schema["const"])
    if "enum" in schema:
        return _union(list(schema["enum"]))
    if "anyOf" in schema:
        return " | ".join(_ts_type(part) for part in schema["anyOf"])
    if "allOf" in schema:
        return " & ".join(_ts_type(part) for part in schema["allOf"])
    kind = schema.get("type")
    if kind == "array":
        item = _ts_type(schema["items"])
        if " | " in item:
            item = f"({item})"
        return f"{item}[]"
    if kind == "string":
        return "string"
    if kind in ("integer", "number"):
        return "number"
    if kind == "boolean":
        return "boolean"
    if kind == "null":
        return "null"
    if kind == "object":
        return _object(schema)
    raise ValueError(f"unsupported schema node: {schema!r}")


def _object(schema: dict[str, Any], overrides: dict[str, str] | None = None) -> str:
    properties: dict[str, Any] = schema.get("properties", {})
    if not properties:
        return "Record<string, unknown>"
    fixed = overrides or {}
    lines = ["{"]
    for field, field_schema in properties.items():
        field_type = fixed.get(field, _ts_type(field_schema))
        lines.append(f"  {field}: {field_type};")
    lines.append("}")
    return "\n".join(lines)


def _definition(name: str, schema: dict[str, Any]) -> str:
    if "enum" in schema:
        return f"export type {_name(name)} = {_union(list(schema['enum']))};"
    if schema.get("type") == "object":
        return f"export type {_name(name)} = {_object(schema)};"
    raise ValueError(f"unsupported definition {name}")


def generate_types() -> str:
    """The exact committed file contents, with a stable order."""
    if not SCHEMA.exists():
        raise SystemExit(
            "Missing tests/fixtures/report.schema.json. "
            "Run `uv run python tests/update_schema.py` first."
        )
    schema: dict[str, Any] = json.loads(SCHEMA.read_text(encoding="utf-8"))
    defs: dict[str, Any] = schema["$defs"]

    reading_order = schema["properties"]["reading_order"]["items"]
    values = reading_order.get("enum")
    if values is None:
        raise ValueError("reading_order is no longer an inline enum")

    sections = [
        HEADER,
        "",
        f"export type ReadingOrder = {_union(list(values))};",
        "",
    ]
    for name in sorted(defs, key=_name):
        sections.append(_definition(name, defs[name]))
        sections.append("")
    sections.append(
        f"export type AnalysisReport = {_object(schema, {'reading_order': 'ReadingOrder[]'})};"
    )
    sections.append(_TAIL)
    text = "\n".join(sections).rstrip("\n") + "\n"
    return text


def main(check: bool = False) -> int:
    text = generate_types()
    if check:
        if not TYPES.exists():
            print(f"Missing {TYPES}. Run `uv run python tests/update_types.py`.")
            return 1
        if TYPES.read_text(encoding="utf-8") != text:
            print(
                f"{TYPES} is out of date. If the change is deliberate, run "
                "`uv run python tests/update_types.py` and review the diff."
            )
            return 1
        print(f"{TYPES} is current.")
        return 0
    TYPES.write_text(text, encoding="utf-8")
    print(f"wrote {TYPES}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail on drift, no write")
    raise SystemExit(main(check=parser.parse_args().check))
