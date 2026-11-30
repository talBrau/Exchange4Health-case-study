"""`uv run backtest`: scores our predictions on past claims, as markdown."""

import argparse
from pathlib import Path

from claimcheck.engine.checker import Checker
from claimcheck.engine.context import Records
from claimcheck.evaluation.backtest import HELD_OUT_FROM, make_cases
from claimcheck.evaluation.report import format_report
from claimcheck.ingestion import PayerDirectory, ingest
from claimcheck.rules import load_payers


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("../data"), help="data pack folder")
    parser.add_argument("--config", type=Path, default=Path("config"), help="config folder")
    parser.add_argument(
        "--score-held-out",
        action="store_true",
        help=f"score the claims submitted from {HELD_OUT_FROM} instead. Once, at the end, by a person's decision",
    )
    args = parser.parse_args(argv)

    data = ingest(args.data, PayerDirectory.from_file(args.config / "payers.yaml"))
    outcomes = {o.claim_id: o for o in data.outcomes}
    payers = load_payers(args.config / "rules", args.data / "payers", {o.claim_id: o.remark for o in data.outcomes})
    checker = Checker(Records(data.visits, data.authorizations), [p.active for p in payers.values()])
    results = checker.check_all(data.claims, outcomes)

    scored = [
        c
        for c in data.claims
        if c.claim_id in outcomes and (c.submitted_date >= HELD_OUT_FROM) == args.score_held_out
    ]
    cases = make_cases(scored, outcomes, results, allow_held_out=args.score_held_out)
    when = "from" if args.score_held_out else "before"
    print(f"# Backtest: {len(cases)} past claims submitted {when} {HELD_OUT_FROM}\n")
    print("Rule sets: " + ", ".join(f"{p.payer_id} v{p.active.version}" for p in payers.values()) + "\n")
    print(format_report(cases))
