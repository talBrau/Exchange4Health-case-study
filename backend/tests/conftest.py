from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import pytest

from claimcheck.domain import Authorization, CheckResult, Claim, Outcome, RuleSet, Visit
from claimcheck.engine.checker import Checker
from claimcheck.engine.context import Records
from claimcheck.ingestion import Ingested, PayerDirectory, ingest
from claimcheck.rules import PayerRules, load_payers

BACKEND = Path(__file__).parent.parent
DATA = BACKEND.parent / "data"


@pytest.fixture
def payers() -> PayerDirectory:
    return PayerDirectory.from_file(BACKEND / "config" / "payers.yaml")


@dataclass
class Pack:
    """The real data pack and rules, read once. Tests must not assert on held-out outcomes."""

    ingested: Ingested
    outcomes: dict[str, Outcome]
    payers: dict[str, PayerRules]

    @property
    def claims(self) -> list[Claim]:
        return self.ingested.claims

    @property
    def past(self) -> list[Claim]:
        return [c for c in self.claims if c.claim_id in self.outcomes]

    @property
    def visits(self) -> list[Visit]:
        return self.ingested.visits

    @property
    def authorizations(self) -> list[Authorization]:
        return self.ingested.authorizations

    def rule_sets(self) -> list[RuleSet]:
        return [p.active for p in self.payers.values()]

    def checker(self) -> Checker:
        return Checker(Records(self.visits, self.authorizations), self.rule_sets())

    @cached_property
    def results(self) -> dict[str, CheckResult]:
        return self.checker().check_all(self.claims, self.outcomes)


@pytest.fixture(scope="session")
def pack() -> Pack:
    ingested = ingest(DATA, PayerDirectory.from_file(BACKEND / "config" / "payers.yaml"))
    outcomes = {o.claim_id: o for o in ingested.outcomes}
    remarks = {o.claim_id: o.remark for o in ingested.outcomes}
    payers = load_payers(BACKEND / "config" / "rules", DATA / "payers", remarks)
    return Pack(ingested, outcomes, payers)
