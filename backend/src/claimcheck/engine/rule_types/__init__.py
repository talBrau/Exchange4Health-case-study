"""Every kind of rule, by name. A new kind is a class here plus its tests. YAML only fills in settings."""

from typing import Any

from claimcheck.engine.rule_types.authorizations import AuthMatches, AuthPresent, AuthUnitsRemaining
from claimcheck.engine.rule_types.base import Fix, RuleType
from claimcheck.engine.rule_types.billing import FilingLimit, ModifierRequired, UnitsMultipleOf
from claimcheck.engine.rule_types.history import DailyMaxUnits, NoDuplicate
from claimcheck.engine.rule_types.visits import UnitsWithinVerifiedTime, VerifiedVisit

ALL: list[RuleType[Any]] = [
    VerifiedVisit(),
    UnitsWithinVerifiedTime(),
    AuthPresent(),
    AuthMatches(),
    AuthUnitsRemaining(),
    FilingLimit(),
    ModifierRequired(),
    DailyMaxUnits(),
    NoDuplicate(),
    UnitsMultipleOf(),
]

RULE_TYPES: dict[str, RuleType[Any]] = {t.name: t for t in ALL}

__all__ = ["RULE_TYPES", "Fix", "RuleType"]
