"""What people read about a rule, from its type and settings. Never from its payer or id."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from claimcheck.domain import Rule

_ROUNDING = {"8_minute": "8-minute rule", "whole_units": "whole units only"}
_WHEN = {"always": "", "weekday": " on weekdays", "weekend": " on weekends"}

# Rule type → (title of a finding, text of the rule with its settings).
_WORDING: dict[str, tuple[str, Callable[[dict[str, Any]], str]]] = {
    "verified_visit": ("No verified visit", lambda s: "Verified visit on the date of service"),
    "units_within_verified_time": (
        "Units above verified time",
        lambda s: f"Units within verified time, {_ROUNDING[s['rounding']]}",
    ),
    "auth_present": ("Authorization missing", lambda s: "Authorization number on every claim"),
    "auth_matches": (
        "Authorization does not match",
        lambda s: "Authorization matches payer, patient, service and date",
    ),
    "auth_units_remaining": ("Above authorized units", lambda s: "Units within what is left on the authorization"),
    "filing_limit": (
        "Submitted too late",
        lambda s: f"Submitted within {s['days']} days of the date of service",
    ),
    "modifier_required": (
        "Wrong or missing modifier",
        lambda s: f"{s['service']} needs modifier {s['modifier']}{_WHEN[s['when']]}",
    ),
    "daily_max_units": ("Above the daily maximum", lambda s: f"At most {s['max_units']} units a day, all services"),
    "no_duplicate": ("Duplicate claim", lambda s: "No duplicate claims"),
    "units_multiple_of": (
        "Not a multiple of the billing increment",
        lambda s: f"Units a multiple of {s['multiple']}",
    ),
}


def finding_title(rule: Rule) -> str:
    return _WORDING[rule.type][0]


def rule_text(rule: Rule) -> str:
    return _WORDING[rule.type][1](rule.settings)


# --- sentences about a rule change ---


@dataclass(frozen=True)
class _Sentences:
    needs: Callable[[dict[str, Any]], str]
    no_longer: Callable[[dict[str, Any]], str]
    value: Callable[[dict[str, Any]], str]
    """What can differ between two rules of this type."""
    missing: str
    """What a claim no longer has when nothing replaces the rule."""


_COUNTED = {"8_minute": "the 8-minute rule", "whole_units": "whole units"}

_SENTENCES: dict[str, _Sentences] = {
    "verified_visit": _Sentences(
        lambda s: "Claims need a verified visit on the date of service",
        lambda s: "Claims no longer need a verified visit",
        lambda s: "",
        "verified visit rule",
    ),
    "units_within_verified_time": _Sentences(
        lambda s: f"Units must fit the verified time, counted by {_COUNTED[s['rounding']]}",
        lambda s: "Units no longer have to fit the verified time",
        lambda s: _COUNTED[s["rounding"]],
        "verified time rule",
    ),
    "auth_present": _Sentences(
        lambda s: "Every claim needs an authorization number",
        lambda s: "Claims no longer need an authorization number",
        lambda s: "",
        "authorization number rule",
    ),
    "auth_matches": _Sentences(
        lambda s: "The authorization must match payer, patient, service and date",
        lambda s: "The authorization no longer has to match payer, patient, service and date",
        lambda s: "",
        "authorization match rule",
    ),
    "auth_units_remaining": _Sentences(
        lambda s: "Units must fit what is left on the authorization",
        lambda s: "Units no longer have to fit what is left on the authorization",
        lambda s: "",
        "authorized units rule",
    ),
    "filing_limit": _Sentences(
        lambda s: f"Claims must be submitted within {s['days']} days of the date of service",
        lambda s: f"The {s['days']}-day filing limit ends",
        lambda s: str(s["days"]),
        "filing limit",
    ),
    "modifier_required": _Sentences(
        lambda s: f"{s['service']}{_WHEN[s['when']]} needs {s['modifier']}",
        lambda s: f"{s['service']}{_WHEN[s['when']]} no longer needs {s['modifier']}",
        lambda s: s["modifier"],
        "modifier rule",
    ),
    "daily_max_units": _Sentences(
        lambda s: f"At most {s['max_units']} units a day for all services together",
        lambda s: f"The limit of {s['max_units']} units a day ends",
        lambda s: str(s["max_units"]),
        "daily limit",
    ),
    "no_duplicate": _Sentences(
        lambda s: "Duplicate claims are not paid",
        lambda s: "Duplicate claims are no longer refused",
        lambda s: "",
        "duplicate rule",
    ),
    "units_multiple_of": _Sentences(
        lambda s: f"Units must be a multiple of {s['multiple']}",
        lambda s: f"Units no longer have to be a multiple of {s['multiple']}",
        lambda s: str(s["multiple"]),
        "billing increment",
    ),
}

# Settings that only say which claims a rule is for. The rest is what it asks of them.
_SCOPE = {"modifier_required": {"service", "when"}}

Slot = tuple[str, ...]


def slots(rule: Rule) -> frozenset[Slot]:
    """The kinds of claim the rule is for. Two rules of a type overlap if they share one."""
    if rule.type not in _SCOPE:
        return frozenset({()})
    s = rule.settings
    days = ("weekday", "weekend") if s["when"] == "always" else (s["when"],)
    return frozenset((s["service"], day) for day in days)


def requirement(rule: Rule) -> dict[str, Any]:
    return {k: v for k, v in rule.settings.items() if k not in _SCOPE.get(rule.type, set())}


def day(d: date) -> str:
    return f"{d:%b} {d.day}, {d.year}"


def needs(rule: Rule, instead_of: Iterable[Rule] = ()) -> str:
    """`instead_of`: the rules it replaces that asked for something else."""
    old = [value(r) + ("" if slots(rule) <= slots(r) else _when(slots(r))) for r in instead_of]
    text = _SENTENCES[rule.type].needs(rule.settings)
    return text + (f", instead of {' and '.join(dict.fromkeys(old))}." if old else ".")


def stays(rule: Rule) -> str:
    if rule.type in _SCOPE:
        return f"{value(rule)} stays{_when(slots(rule))}."
    return f"{_SENTENCES[rule.type].needs(rule.settings)}, as before."


def no_longer(rule: Rule) -> str:
    return f"{_SENTENCES[rule.type].no_longer(rule.settings)}."


def value(rule: Rule) -> str:
    return _SENTENCES[rule.type].value(rule.settings)


def scope_label(rule: Rule) -> str:
    return "" if rule.type not in _SCOPE else _label(slots(rule))


def gap(rule: Rule, missing: frozenset[Slot], first: date, last: date) -> str:
    """Of what the rule covered, these claims have no such rule on these days."""
    days = f"from {day(first)}" if last == date.max else f"from {day(first)} to {day(last)}"
    what = f"no {_SENTENCES[rule.type].missing}"
    if rule.type not in _SCOPE:
        return f"{what[0].upper()}{what[1:]} {days}."
    return f"{_label(missing)}: {what} for {rule.settings['service']} {days}."


def _when(of: frozenset[Slot]) -> str:
    days = {s[-1] for s in of if s}
    return _WHEN[days.pop()] if len(days) == 1 else ""


def _label(of: frozenset[Slot]) -> str:
    return {"": "Every day", " on weekdays": "Weekdays", " on weekends": "Weekends"}[_when(of)]
