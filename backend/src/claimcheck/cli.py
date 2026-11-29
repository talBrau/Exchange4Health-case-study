"""`uv run ingest`: reads the data pack into a local SQLite database and prints the import report."""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from claimcheck.domain import Authorization, Claim, Outcome, Payer, Visit
from claimcheck.ingestion import Ingested, MissingColumnsError, PayerDirectory, ingest
from claimcheck.storage import Repository


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("../data"), help="data pack folder")
    parser.add_argument("--payers", type=Path, default=Path("config/payers.yaml"), help="payer config")
    parser.add_argument("--db", type=Path, default=Path("claims.db"), help="SQLite file to (re)create")
    args = parser.parse_args(argv)

    try:
        ingested = ingest(args.data, PayerDirectory.from_file(args.payers))
    except MissingColumnsError as e:
        sys.exit(f"Import stopped, nothing saved: {e}")
    with closing(sqlite3.connect(args.db)) as conn, conn:
        store(Repository(conn), ingested)
    print(ingested.report.format())
    print(f"\nSaved to {args.db}")


def store(repo: Repository, ingested: Ingested) -> None:
    repo.reset()
    repo.save(Payer, ingested.payers)
    repo.save(Claim, ingested.claims)
    repo.save(Outcome, ingested.outcomes)
    repo.save(Visit, ingested.visits)
    repo.save(Authorization, ingested.authorizations)
