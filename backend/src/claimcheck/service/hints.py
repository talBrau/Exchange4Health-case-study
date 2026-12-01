"""Notes for the approver on what no check can decide. They never block."""

from datetime import date, timedelta

from claimcheck.domain import Rule, RuleEnd
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.rules.describe import settings_schema

SHORT = 4
"""Words. A quote this short is found in almost any document."""


def add_notes(rule: Rule) -> list[str]:
    quote = rule.source.quote or ""
    # A choice between fixed values (e.g. `weekend`) is rarely worded like that in a document.
    schema = settings_schema(RULE_TYPES[rule.type])
    values = [str(v) for name, v in rule.settings.items() if name in schema and "enum" not in schema[name]]
    notes = [f"“{value}” is not in the quote" for value in values if value not in quote]
    dates = [rule.effective_from, rule.effective_to]
    return _short(quote) + notes + [f"{d} is not in the quote" for d in dates if d and not _has_date(quote, d)]


def end_notes(end: RuleEnd) -> list[str]:
    """The document usually gives the first day of the new rule, the day after the last day of the old one."""
    days = [end.effective_to]
    if end.effective_to < date.max:
        days.append(end.effective_to + timedelta(days=1))
    dated = any(_has_date(end.quote, day) for day in days)
    return _short(end.quote) + ([] if dated else [f"Neither {end.effective_to} nor the day after is in the quote"])


def _short(quote: str) -> list[str]:
    words = len(quote.split())
    return [f"Very short quote: {words} word{'s' if words != 1 else ''}"] if words <= SHORT else []


def _has_date(quote: str, d: date) -> bool:
    text = " ".join(quote.replace("*", "").replace(",", "").split()).lower()
    forms = (f"{d.day} {d:%B} {d.year}", f"{d:%B} {d.day} {d.year}", f"{d:%b} {d.day} {d.year}", f"{d:%m/%d/%Y}", f"{d}")
    return any(form.lower() in text for form in forms)
