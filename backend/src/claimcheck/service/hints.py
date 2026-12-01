"""Notes for the approver on what no check can decide. They never block."""

import re
from datetime import date, timedelta

from claimcheck.domain import Rule, RuleEnd
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.rules.describe import settings_schema
from claimcheck.rules.wording import day
from claimcheck.service.shapes import Note

SHORT = 4
"""Words. A quote this short is found in almost any document."""

_DATE = re.compile(
    r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\b|\b(19|20)\d\d\b"
)


def add_notes(rule: Rule, by_ai: Rule, start_follows: bool) -> list[Note]:
    """`start_follows`: the start is the day after the old rule's end, so this quote need not give it."""
    quote = rule.source.quote or ""
    # A choice between fixed values (e.g. `weekend`) is rarely worded like that in a document.
    schema = settings_schema(RULE_TYPES[rule.type])
    names = [n for n in rule.settings if n in schema and "enum" not in schema[n]]
    values = [(str(rule.settings[n]), rule.settings[n] == by_ai.settings.get(n)) for n in names]
    texts = _short(quote) + [
        f"{_who(ai)} used {v}, which is not in this sentence. Is that right?" for v, ai in values if v not in quote
    ]
    start, end = rule.effective_from, rule.effective_to
    if start and not start_follows and not _has_date(quote, start):
        texts.append(_date_note(quote, "start date", start, start == by_ai.effective_from))
    if end and not _has_date(quote, end):
        texts.append(_date_note(quote, "last day", end, end == by_ai.effective_to))
    return [Note(text=t, quote=quote) for t in texts]


def end_notes(end: RuleEnd, by_ai: RuleEnd) -> list[Note]:
    """The document usually gives the first day of the new rule, the day after the last day of the old one."""
    texts, last = _short(end.quote), end.effective_to
    following = last + timedelta(days=1) if last < date.max else None
    if not _has_date(end.quote, last) and not (following and _has_date(end.quote, following)):
        # Worded like the new rule's own note, so that both are shown as one.
        what, d = ("start date", following) if following else ("last day", last)
        texts.append(_date_note(end.quote, what, d, last == by_ai.effective_to))
    return [Note(text=t, quote=end.quote) for t in texts]


def _date_note(quote: str, what: str, d: date, ai: bool) -> str:
    said = f"gives another date than {day(d)}" if _DATE.search(quote.lower()) else f"gives no {what}"
    return f"This sentence {said}. {_who(ai)} used {day(d)} as the {what}. Is that right?"


def _who(ai: bool) -> str:
    return "The AI" if ai else "A person"


def _short(quote: str) -> list[str]:
    words = len(quote.split())
    short = f"The source is only {words} word{'s' if words != 1 else ''} long. Does the bulletin really say this?"
    return [short] if words <= SHORT else []


def _has_date(quote: str, d: date) -> bool:
    text = " ".join(quote.replace("*", "").replace(",", "").split()).lower()
    forms = (f"{d.day} {d:%B} {d.year}", f"{d:%B} {d.day} {d.year}", f"{d:%b} {d.day} {d.year}", f"{d:%m/%d/%Y}", f"{d}")
    return any(form.lower() in text for form in forms)
