"""Everything a rule type may look at besides the claim itself. No outcomes."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from claimcheck.domain import Authorization, Claim, ServiceCode, VerificationStatus, Visit
from claimcheck.engine.ledger import LedgerView


@dataclass(frozen=True)
class CheckContext:
    visits: tuple[Visit, ...]
    """Same patient, service and clock-in date as the claim, whatever their verification status."""
    authorization: Authorization | None
    """The one the claim quotes, if it exists. It may be wrong for the claim."""
    covering_authorizations: tuple[Authorization, ...]
    """Those that fit the claim's payer, patient, service and date, whether quoted or not."""
    ledger: LedgerView
    """As it was when the claim was submitted."""

    @property
    def verified_visits(self) -> list[Visit]:
        return [v for v in self.visits if v.verification_status == VerificationStatus.VERIFIED]

    @property
    def verified_minutes(self) -> int:
        """All the day's verified visits, added together."""
        return sum(v.minutes() for v in self.verified_visits)


class Records:
    """Visits and authorizations, indexed so that a claim's context is quick to build."""

    def __init__(self, visits: Iterable[Visit], authorizations: Iterable[Authorization]) -> None:
        self._visits: dict[tuple[str, ServiceCode, date], list[Visit]] = defaultdict(list)
        for visit in sorted(visits, key=lambda v: (v.clock_in, v.visit_id)):
            self._visits[visit.patient_id, visit.service_code, visit.service_date].append(visit)
        self._authorizations = {a.auth_id: a for a in authorizations}
        self._by_patient: dict[str, list[Authorization]] = defaultdict(list)
        for auth in self._authorizations.values():
            self._by_patient[auth.patient_id].append(auth)

    def context(self, claim: Claim, ledger: LedgerView) -> CheckContext:
        return CheckContext(
            visits=tuple(self._visits.get((claim.patient_id, claim.service_code, claim.date_of_service), ())),
            authorization=self._authorizations.get(claim.auth_id) if claim.auth_id else None,
            covering_authorizations=tuple(a for a in self._by_patient.get(claim.patient_id, ()) if a.covers(claim)),
            ledger=ledger,
        )
