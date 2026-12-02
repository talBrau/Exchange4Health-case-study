"""`uv run predict`: writes predictions.csv (claim_id,status,denial_code) for the claims to check."""

import argparse
import csv
from collections.abc import Iterable, Mapping
from pathlib import Path

from claimcheck.domain import CheckResult, Claim, ClaimStatus
from claimcheck.engine.checker import Checker
from claimcheck.engine.context import Records
from claimcheck.ingestion import PayerDirectory, ingest
from claimcheck.rules import load_payers

HEADER = ["claim_id", "status", "denial_code"]


def rows(open_claims: Iterable[Claim], results: Mapping[str, CheckResult]) -> list[list[str]]:
    """One row per open claim, in submission order. The code is empty when we predict paid."""
    out = []
    for claim in open_claims:
        r = results[claim.claim_id]
        code = r.predicted_denial_code if r.predicted_status == ClaimStatus.DENIED else None
        out.append([claim.claim_id, r.predicted_status.value, code.value if code else ""])
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("../data"), help="data pack folder")
    parser.add_argument("--config", type=Path, default=Path("config"), help="config folder")
    parser.add_argument("--out", type=Path, default=Path("../predictions.csv"), help="where to write")
    args = parser.parse_args(argv)

    data = ingest(args.data, PayerDirectory.from_file(args.config / "payers.yaml"))
    outcomes = {o.claim_id: o for o in data.outcomes}
    payers = load_payers(args.config / "rules", args.data / "payers", {o.claim_id: o.remark for o in data.outcomes})
    results = Checker(Records(data.visits, data.authorizations), [p.active for p in payers.values()]).check_all(
        data.claims, outcomes
    )
    table = rows([c for c in data.claims if c.claim_id not in outcomes], results)
    with args.out.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows(table)
    denied = sum(1 for r in table if r[1] == ClaimStatus.DENIED.value)
    print(f"Wrote {len(table)} predictions to {args.out}: {denied} denied, {len(table) - denied} paid.")
