"""CSV adapter → normalizer → validator → dedupe, for each file in the data pack."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import ValidationError

from claimcheck.domain import Authorization, Claim, Outcome, Payer, Visit
from claimcheck.ingestion import normalize
from claimcheck.ingestion.csv_adapter import read_rows
from claimcheck.ingestion.dedupe import dedupe
from claimcheck.ingestion.payers import PayerDirectory
from claimcheck.ingestion.report import FileReport, ImportReport, SetAside

T = TypeVar("T")


@dataclass(frozen=True)
class Ingested:
    payers: list[Payer]
    claims: list[Claim]
    """Past claims, then claims to check. A claim to check has no outcome."""
    outcomes: list[Outcome]
    visits: list[Visit]
    authorizations: list[Authorization]
    report: ImportReport


def ingest(data_dir: Path, payers: PayerDirectory) -> Ingested:
    history, history_report = load_file(
        data_dir / "claims_history.csv",
        lambda row: (
            Claim.model_validate(normalize.claim(row, payers)),
            Outcome.model_validate(normalize.outcome(row)),
        ),
        key=lambda pair: pair[0].claim_id,
    )
    to_check, to_check_report = load_file(
        data_dir / "claims_to_check.csv",
        lambda row: Claim.model_validate(normalize.claim(row, payers)),
        key=lambda c: c.claim_id,
    )
    visits, visits_report = load_file(
        data_dir / "evv_visits.csv",
        lambda row: Visit.model_validate(normalize.visit(row)),
        key=lambda v: v.visit_id,
    )
    auths, auths_report = load_file(
        data_dir / "authorizations.csv",
        lambda row: Authorization.model_validate(normalize.authorization(row, payers)),
        key=lambda a: a.auth_id,
    )
    return Ingested(
        payers=payers.payers,
        claims=[c for c, _ in history] + to_check,
        outcomes=[o for _, o in history],
        visits=visits,
        authorizations=auths,
        report=ImportReport([history_report, to_check_report, visits_report, auths_report]),
    )


def load_file(path: Path, parse: Callable[[dict[str, str]], T], key: Callable[[T], str]) -> tuple[list[T], FileReport]:
    """Every row ends up loaded, dropped as identical, or set aside with its row number and reason."""
    parsed: list[tuple[int, T]] = []
    set_aside: list[SetAside] = []
    read = 0
    for line, row in read_rows(path):
        read += 1
        try:
            parsed.append((line, parse(row)))
        except ValueError as e:  # pydantic's ValidationError is a ValueError
            set_aside.append(SetAside(row=line, reason=_reason(e)))

    deduped = dedupe(parsed, key)
    report = FileReport(
        file=path.name,
        read=read,
        loaded=len(deduped.kept),
        dropped_identical=deduped.dropped_identical,
        set_aside=sorted(set_aside + deduped.conflicts, key=lambda s: s.row),
    )
    return deduped.kept, report


def _reason(error: ValueError) -> str:
    if not isinstance(error, ValidationError):
        return str(error)
    parts = []
    for e in error.errors():
        field = ".".join(str(part) for part in e["loc"])
        parts.append(f"{field}: {e['msg']} ({e['input']!r})" if field else e["msg"])
    return "; ".join(parts)
