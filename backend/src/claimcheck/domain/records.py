"""What the agency and the payer record: payers, claims, outcomes, visits, authorizations."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import Field, model_validator

from claimcheck.domain.base import Entity


class ServiceCode(StrEnum):
    PERSONAL_CARE = "T1019"
    RESPITE = "T1005"
    ATTENDANT_CARE = "S5125"


class FrequencyCode(StrEnum):
    NEW = "1"
    CORRECTION = "7"


class ClaimStatus(StrEnum):
    PAID = "paid"
    DENIED = "denied"


class DenialCode(StrEnum):
    D01 = "D01"
    D02 = "D02"
    D03 = "D03"
    D04 = "D04"
    D05 = "D05"
    D06 = "D06"
    D07 = "D07"
    D08 = "D08"
    D09 = "D09"
    D10 = "D10"
    D99 = "D99"


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    MANUAL_EDIT_PENDING = "manual_edit_pending"
    REJECTED = "rejected"


class Payer(Entity):
    payer_id: str
    name: str


class Claim(Entity):
    """A request to be paid for one patient, one service, one day. Never carries its outcome."""

    claim_id: str
    agency_id: str
    payer_id: str
    patient_id: str
    service_code: ServiceCode
    date_of_service: date
    submitted_date: date
    units: int = Field(gt=0)
    auth_id: str | None
    modifier: str | None
    frequency_code: FrequencyCode
    original_claim_id: str | None
    billed_amount: Decimal


class Outcome(Entity):
    """What the payer decided on a past claim. Kept apart from Claim so checks cannot see it."""

    claim_id: str
    status: ClaimStatus
    paid_amount: Decimal | None
    denial_code: DenialCode | None
    remark: str | None


class Visit(Entity):
    """An EVV visit. It belongs to its clock-in date, even when it runs past midnight."""

    visit_id: str
    caregiver_id: str
    patient_id: str
    service_code: ServiceCode
    clock_in: datetime
    clock_out: datetime
    verification_status: VerificationStatus

    @model_validator(mode="after")
    def _ends_after_start(self) -> "Visit":
        if self.clock_out <= self.clock_in:
            raise ValueError("clock_out must be after clock_in")
        return self

    @property
    def service_date(self) -> date:
        return self.clock_in.date()

    def minutes(self) -> int:
        return int((self.clock_out - self.clock_in).total_seconds() // 60)


class Authorization(Entity):
    """The payer's prior approval for a patient and service, over dates, for a number of units."""

    auth_id: str
    payer_id: str
    patient_id: str
    service_code: ServiceCode
    start_date: date
    end_date: date
    units_authorized: int = Field(ge=0)

    @model_validator(mode="after")
    def _ends_after_start(self) -> "Authorization":
        if self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self

    def covers(self, claim: Claim) -> bool:
        """Same payer, patient and service, and the date of service within start and end, both included."""
        return (
            self.payer_id == claim.payer_id
            and self.patient_id == claim.patient_id
            and self.service_code == claim.service_code
            and self.start_date <= claim.date_of_service <= self.end_date
        )
