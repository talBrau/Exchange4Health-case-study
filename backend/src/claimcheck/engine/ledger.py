"""What earlier claims leave behind for later ones."""

from collections import defaultdict
from datetime import date
from typing import Protocol

from claimcheck.domain import Claim, ServiceCode


class LedgerView(Protocol):
    """What rule types may read. They cannot record."""

    def units_used(self, auth_id: str) -> int:
        """Units of this authorization used by earlier claims, paid or, if still open, predicted paid."""

    def paid_units(self, payer_id: str, patient_id: str, day: date) -> int:
        """Units of the patient's earlier claims that day, all services, paid or, if still open, predicted paid."""

    def earlier_claim(self, claim: Claim) -> str | None:
        """First claim seen for the same payer, patient, service and day, paid or not."""


class Ledger:
    """Holds totals, never an outcome: the checker tells it whether each claim was paid."""

    def __init__(self) -> None:
        self._used: dict[str, int] = defaultdict(int)
        self._paid: dict[tuple[str, str, date], int] = defaultdict(int)
        self._seen: dict[tuple[str, str, ServiceCode, date], str] = {}

    def record(self, claim: Claim, *, paid: bool) -> None:
        """Every claim counts as seen. Only a paid one uses units."""
        self._seen.setdefault(_key(claim), claim.claim_id)
        if paid:
            if claim.auth_id is not None:
                self._used[claim.auth_id] += claim.units
            self._paid[claim.payer_id, claim.patient_id, claim.date_of_service] += claim.units

    def units_used(self, auth_id: str) -> int:
        return self._used.get(auth_id, 0)

    def paid_units(self, payer_id: str, patient_id: str, day: date) -> int:
        return self._paid.get((payer_id, patient_id, day), 0)

    def earlier_claim(self, claim: Claim) -> str | None:
        return self._seen.get(_key(claim))


def _key(claim: Claim) -> tuple[str, str, ServiceCode, date]:
    return claim.payer_id, claim.patient_id, claim.service_code, claim.date_of_service
