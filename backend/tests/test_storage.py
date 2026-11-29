import sqlite3
from pathlib import Path

import pytest

from claimcheck.cli import main, store
from claimcheck.domain import Authorization, Claim, Outcome, Payer, Visit
from claimcheck.ingestion import Ingested, PayerDirectory, ingest
from claimcheck.storage import Repository
from claimcheck.storage.sqlite import TABLES
from tests.conftest import BACKEND, DATA


@pytest.fixture(scope="module")
def ingested() -> Ingested:
    return ingest(DATA, PayerDirectory.from_file(BACKEND / "config" / "payers.yaml"))


def test_tables_match_entity_fields() -> None:
    repo_conn = sqlite3.connect(":memory:")
    Repository(repo_conn).reset()
    for entity_type, table in TABLES.items():
        columns = [row[1] for row in repo_conn.execute(f"PRAGMA table_info({table})")]
        assert columns == list(entity_type.model_fields)


def test_save_and_read_back_gives_equal_entities(ingested: Ingested) -> None:
    repo = Repository(sqlite3.connect(":memory:"))
    store(repo, ingested)
    assert repo.all(Payer) == ingested.payers
    assert repo.all(Claim) == ingested.claims
    assert repo.all(Outcome) == ingested.outcomes
    assert repo.all(Visit) == ingested.visits
    assert repo.all(Authorization) == ingested.authorizations


def test_ingesting_twice_gives_same_content(tmp_path: Path) -> None:
    db = tmp_path / "claims.db"
    args = ["--data", str(DATA), "--payers", str(BACKEND / "config" / "payers.yaml"), "--db", str(db)]

    def dump() -> list[list[tuple[object, ...]]]:
        conn = sqlite3.connect(db)
        try:
            return [list(conn.execute(f"SELECT * FROM {table} ORDER BY 1")) for table in TABLES.values()]
        finally:
            conn.close()

    main(args)
    first = dump()
    main(args)
    assert dump() == first
    assert len(first[1]) == 3830 + 546
