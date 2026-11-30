"""The answer the model must give, and its JSON schema, generated from the rule types.

The model only says what it read. Ids, denial codes and the result are filled in by code.
"""

from datetime import date
from typing import Any, Union

from pydantic import create_model

from claimcheck.domain.base import Entity
from claimcheck.engine.rule_types import RULE_TYPES


class DraftRule(Entity):
    type: str
    settings: dict[str, Any]
    effective_from: date | None
    effective_to: date | None
    quote: str


class DraftEnd(Entity):
    rule_id: str
    effective_to: date
    quote: str


class Unsupported(Entity):
    """A requirement in the document that no rule type can express."""

    quote: str
    reason: str


class Draft(Entity):
    adds: list[DraftRule]
    ends: list[DraftEnd]
    unsupported: list[Unsupported]


def schema() -> dict[str, Any]:
    """Draft, with the settings spelled out. It limits what the model can write; the checks still decide."""
    settings: Any = Union[tuple(dict.fromkeys(t.schema for t in RULE_TYPES.values()))]
    rule: Any = create_model("DraftRule", __base__=DraftRule, settings=(settings, ...))
    result: Any = create_model("Draft", __base__=Draft, adds=(list[rule], ...))
    sent: dict[str, Any] = result.model_json_schema()
    sent["$defs"]["DraftRule"]["properties"]["type"] = {"type": "string", "enum": list(RULE_TYPES)}
    return sent
