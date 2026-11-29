"""Turns raw text rows into clean values. The entities then validate them.

Codes are trimmed and upper-cased, empty optional values become None,
dates may be YYYY-MM-DD or MM/DD/YYYY.
"""

from datetime import date, datetime

from claimcheck.ingestion.csv_adapter import Row
from claimcheck.ingestion.payers import PayerDirectory

Values = dict[str, object]

CLAIM_COLUMNS = (
    "claim_id", "agency_id", "payer", "patient_id", "service_code", "date_of_service", "submitted_date",
    "units", "auth_id", "modifier", "frequency_code", "original_claim_id", "billed_amount",
)  # fmt: skip
OUTCOME_COLUMNS = ("status", "paid_amount", "denial_code", "remark")
VISIT_COLUMNS = (
    "visit_id", "caregiver_id", "patient_id", "service_code", "clock_in", "clock_out", "verification_status",
)  # fmt: skip
AUTHORIZATION_COLUMNS = (
    "auth_id", "patient_id", "payer_id", "service_code", "start_date", "end_date", "units_authorized",
)  # fmt: skip

_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y")


def text(value: str) -> str | None:
    value = value.strip()
    return value or None


def code(value: str) -> str | None:
    value = value.strip().upper()
    return value or None


def parse_date(row: Row, column: str) -> date:
    value = row[column].strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"{column}: unreadable date {value!r}")


def claim(row: Row, payers: PayerDirectory) -> Values:
    return {
        "claim_id": text(row["claim_id"]),
        "agency_id": text(row["agency_id"]),
        "payer_id": payers.resolve(row["payer"]),
        "patient_id": text(row["patient_id"]),
        "service_code": code(row["service_code"]),
        "date_of_service": parse_date(row, "date_of_service"),
        "submitted_date": parse_date(row, "submitted_date"),
        "units": text(row["units"]),
        "auth_id": code(row["auth_id"]),
        "modifier": code(row["modifier"]),
        "frequency_code": text(row["frequency_code"]),
        "original_claim_id": text(row["original_claim_id"]),
        "billed_amount": text(row["billed_amount"]),
    }


def outcome(row: Row) -> Values:
    return {
        "claim_id": text(row["claim_id"]),
        "status": text(row["status"].lower()),
        "paid_amount": text(row["paid_amount"]),
        "denial_code": code(row["denial_code"]),
        "remark": text(row["remark"]),
    }


def visit(row: Row) -> Values:
    return {
        "visit_id": text(row["visit_id"]),
        "caregiver_id": text(row["caregiver_id"]),
        "patient_id": text(row["patient_id"]),
        "service_code": code(row["service_code"]),
        "clock_in": text(row["clock_in"]),
        "clock_out": text(row["clock_out"]),
        "verification_status": text(row["verification_status"].lower()),
    }


def authorization(row: Row, payers: PayerDirectory) -> Values:
    return {
        "auth_id": code(row["auth_id"]),
        "payer_id": payers.resolve(row["payer_id"]),
        "patient_id": text(row["patient_id"]),
        "service_code": code(row["service_code"]),
        "start_date": parse_date(row, "start_date"),
        "end_date": parse_date(row, "end_date"),
        "units_authorized": text(row["units_authorized"]),
    }
