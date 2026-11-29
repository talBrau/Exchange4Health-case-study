"""CSV adapter → normalizer → validator → dedupe, for each file in the data pack."""

from collections.abc import Callable, Collection
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Generic, TypeVar

from pydantic import ValidationError

from claimcheck.domain import Authorization, Claim, Outcome, Payer, Visit
from claimcheck.ingestion import normalize
from claimcheck.ingestion.csv_adapter import Row, read_rows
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


@dataclass(frozen=True)
class Loaded(Generic[T]):
    items: list[tuple[int, T]]
    """(line number, item) for every loaded row."""
    report: FileReport


def ingest(data_dir: Path, payers: PayerDirectory) -> Ingested:
    history = load_file(
        data_dir / "claims_history.csv",
        normalize.CLAIM_COLUMNS + normalize.OUTCOME_COLUMNS,
        lambda row: (
            Claim.model_validate(normalize.claim(row, payers)),
            Outcome.model_validate(normalize.outcome(row)),
        ),
        key=lambda pair: pair[0].claim_id,
    )
    to_check = load_file(
        data_dir / "claims_to_check.csv",
        normalize.CLAIM_COLUMNS,
        lambda row: Claim.model_validate(normalize.claim(row, payers)),
        key=lambda c: c.claim_id,
    )
    history, to_check = _set_aside_shared_ids(history, to_check)
    visits = load_file(
        data_dir / "evv_visits.csv",
        normalize.VISIT_COLUMNS,
        lambda row: Visit.model_validate(normalize.visit(row)),
        key=lambda v: v.visit_id,
    )
    auths = load_file(
        data_dir / "authorizations.csv",
        normalize.AUTHORIZATION_COLUMNS,
        lambda row: Authorization.model_validate(normalize.authorization(row, payers)),
        key=lambda a: a.auth_id,
    )
    return Ingested(
        payers=payers.payers,
        claims=[c for _, (c, _) in history.items] + [c for _, c in to_check.items],
        outcomes=[o for _, (_, o) in history.items],
        visits=[v for _, v in visits.items],
        authorizations=[a for _, a in auths.items],
        report=ImportReport([history.report, to_check.report, visits.report, auths.report]),
    )


def load_file(
    path: Path, columns: Collection[str], parse: Callable[[Row], T], key: Callable[[T], str]
) -> Loaded[T]:
    """Every row ends up loaded, dropped as identical, or set aside with its row number and reason."""
    parsed: list[tuple[int, T]] = []
    set_aside: list[SetAside] = []
    read = 0
    for line, row in read_rows(path, columns):
        read += 1
        try:
            if isinstance(row, str):
                raise ValueError(row)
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
    return Loaded(deduped.kept, report)


def _set_aside_shared_ids(
    history: Loaded[tuple[Claim, Outcome]], to_check: Loaded[Claim]
) -> tuple[Loaded[tuple[Claim, Outcome]], Loaded[Claim]]:
    """A claim id in both claim files: we cannot know which is right, so every copy is set aside."""
    history_lines = {pair[0].claim_id: line for line, pair in history.items}
    to_check_lines = {c.claim_id: line for line, c in to_check.items}
    shared = history_lines.keys() & to_check_lines.keys()
    if not shared:
        return history, to_check

    def reason(claim_id: str) -> str:
        return (
            f"{claim_id}: same id in {history.report.file} row {history_lines[claim_id]} "
            f"and {to_check.report.file} row {to_check_lines[claim_id]}"
        )

    def without_shared(loaded: Loaded[T], lines: dict[str, int]) -> Loaded[T]:
        aside = [SetAside(row=lines[claim_id], reason=reason(claim_id)) for claim_id in shared]
        kept = [(line, item) for line, item in loaded.items if line not in {s.row for s in aside}]
        report = replace(
            loaded.report,
            loaded=len(kept),
            set_aside=sorted(loaded.report.set_aside + aside, key=lambda s: s.row),
        )
        return Loaded(kept, report)

    return without_shared(history, history_lines), without_shared(to_check, to_check_lines)


def _reason(error: ValueError) -> str:
    if not isinstance(error, ValidationError):
        return str(error)
    parts = []
    for e in error.errors():
        field = ".".join(str(part) for part in e["loc"])
        parts.append(f"{field}: {e['msg']} ({e['input']!r})" if field else e["msg"])
    return "; ".join(parts)
