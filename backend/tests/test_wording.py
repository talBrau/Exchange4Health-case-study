import pytest

from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.rules import wording
from tests.conftest import Pack
from tests.factories import rule


def test_every_rule_type_has_wording() -> None:
    assert wording._WORDING.keys() == RULE_TYPES.keys()


def test_every_rule_in_use_has_a_text_without_its_payers_name(pack: Pack) -> None:
    for payer in pack.payers.values():
        for rule_set in payer.versions.values():
            for r in rule_set.rules:
                text = wording.rule_text(r) + wording.finding_title(r)
                assert text and not any(name in text for name in ("Northwind", "Harbor", "Summit"))


@pytest.mark.parametrize(
    ("when", "text"),
    [("always", "needs modifier X1"), ("weekday", "modifier X1 on weekdays"), ("weekend", "modifier X1 on weekends")],
)
def test_text_follows_the_settings(when: str, text: str) -> None:
    r = rule("modifier_required", service="T1019", modifier="X1", when=when)
    assert wording.rule_text(r).endswith(text)
