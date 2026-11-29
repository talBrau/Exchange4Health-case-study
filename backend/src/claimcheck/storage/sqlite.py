"""Saves entities to SQLite and reads them back. One table per entity, one column per field.

Rules are not stored here: they live in YAML.
"""

import sqlite3
from collections.abc import Sequence
from typing import TypeVar

from claimcheck.domain import Authorization, Claim, Outcome, Payer, Visit
from claimcheck.domain.base import Entity

E = TypeVar("E", bound=Entity)

TABLES: dict[type[Entity], str] = {
    Payer: "payers",
    Claim: "claims",
    Outcome: "outcomes",
    Visit: "visits",
    Authorization: "authorizations",
}

# Dates and datetimes are ISO text; money is text so Decimal round-trips exactly.
SCHEMA = """
CREATE TABLE payers (
    payer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    agency_id TEXT NOT NULL,
    payer_id TEXT NOT NULL REFERENCES payers,
    patient_id TEXT NOT NULL,
    service_code TEXT NOT NULL,
    date_of_service TEXT NOT NULL,
    submitted_date TEXT NOT NULL,
    units INTEGER NOT NULL,
    auth_id TEXT,
    modifier TEXT,
    frequency_code TEXT NOT NULL,
    original_claim_id TEXT,
    billed_amount TEXT NOT NULL
);
CREATE TABLE outcomes (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    status TEXT NOT NULL,
    paid_amount TEXT,
    denial_code TEXT,
    remark TEXT
);
CREATE TABLE visits (
    visit_id TEXT PRIMARY KEY,
    caregiver_id TEXT NOT NULL,
    patient_id TEXT NOT NULL,
    service_code TEXT NOT NULL,
    clock_in TEXT NOT NULL,
    clock_out TEXT NOT NULL,
    verification_status TEXT NOT NULL
);
CREATE TABLE authorizations (
    auth_id TEXT PRIMARY KEY,
    payer_id TEXT NOT NULL REFERENCES payers,
    patient_id TEXT NOT NULL,
    service_code TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    units_authorized INTEGER NOT NULL
);
"""


class Repository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._conn.row_factory = sqlite3.Row

    def reset(self) -> None:
        """Drops and recreates every table, so a fresh import gives the same content."""
        for table in TABLES.values():
            self._conn.execute(f"DROP TABLE IF EXISTS {table}")
        self._conn.executescript(SCHEMA)

    def save(self, entity_type: type[E], items: Sequence[E]) -> None:
        columns = list(entity_type.model_fields)
        sql = (
            f"INSERT INTO {TABLES[entity_type]} ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' for _ in columns)})"
        )
        rows = [tuple(item.model_dump(mode="json").values()) for item in items]
        self._conn.executemany(sql, rows)

    def all(self, entity_type: type[E]) -> list[E]:
        """Every row, in the order it was saved."""
        cursor = self._conn.execute(f"SELECT * FROM {TABLES[entity_type]} ORDER BY rowid")
        return [entity_type.model_validate(dict(row)) for row in cursor]
