"""What people read about a rule, from its type and settings. Never from its payer or id."""

from collections.abc import Callable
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
