"""`uv run rule-types`: writes the list of rule types, generated from the code.

For people, and for the AI reader, which may only use these types and settings.
"""

from pathlib import Path
from typing import Any

from claimcheck.engine.rule_types import RULE_TYPES, RuleType

OUTPUT = Path("../context/rule_types.md")

HEADER = """\
# Rule types

Generated from `backend/src/claimcheck/engine/rule_types/` by `uv run rule-types`. Do not edit by hand.

A rule picks one type and fills in its settings. A setting not listed is an error.
Two rules of one type must not apply to the same claim on the same date of service.
"""


def describe() -> str:
    return "\n".join([HEADER, *(_section(t) for t in RULE_TYPES.values())])


def _section(rule_type: RuleType[Any]) -> str:
    doc = [line.strip() for line in (rule_type.__doc__ or "").strip().splitlines() if line.strip()]
    lines = [f"## `{rule_type.name}`", "", *doc, "", f"Usual denial code: {rule_type.usual_code}"]
    properties = settings_schema(rule_type)
    if not properties:
        return "\n".join([*lines, "", "No settings.", ""])
    lines += ["", "| Setting | Value | Meaning |", "|---|---|---|"]
    for name, spec in properties.items():
        lines.append(f"| `{name}` | {_values(spec)} | {spec['description']} |")
    return "\n".join([*lines, ""])


def settings_schema(rule_type: RuleType[Any]) -> dict[str, dict[str, Any]]:
    """Setting → its JSON schema, with references filled in."""
    schema = rule_type.schema.model_json_schema()
    return {
        name: {**schema.get("$defs", {}).get(spec.get("$ref", "").rpartition("/")[2], {}), **spec}
        for name, spec in schema.get("properties", {}).items()
    }


def _values(spec: dict[str, Any]) -> str:
    if "enum" in spec:
        return " or ".join(f"`{v}`" for v in spec["enum"])
    if spec["type"] == "integer":
        return f"whole number from 1 to {spec['maximum']}"
    return "text"


def main() -> None:
    OUTPUT.write_text(describe(), encoding="utf-8")
    print(f"Wrote {OUTPUT}")
