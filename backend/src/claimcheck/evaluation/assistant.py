"""`uv run evaluate-assistant`: asks the real model the questions in config/assistant_cases.yaml. Costs money.

Own database, with one uploaded bulletin that waits for a decision. Claims held out from the backtest are hidden from
the assistant, so no answer can use them. What it prints is for a person to check by hand.
"""

import argparse
import asyncio
import dataclasses
import json
import re
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from claimcheck import cli
from claimcheck.api.assistant import reads
from claimcheck.assistant import Answer, Ask, Reads, Reply, Request, answer
from claimcheck.assistant.claude import ask_claude
from claimcheck.authoring import ModelError
from claimcheck.authoring.claude import has_key
from claimcheck.authoring.reader import read_document
from claimcheck.domain import Authorization, Claim, DocumentKind, Outcome, Payer, SourceDocument, Visit
from claimcheck.evaluation.backtest import HELD_OUT_FROM
from claimcheck.rules import RuleFiles, load_payers
from claimcheck.service import ClaimService, PayerService, ProposalService, shapes
from claimcheck.service.errors import not_found
from claimcheck.storage import ProposalStore, Repository, WorkStore

# Dollars per million tokens of claude-sonnet-5-5.
PRICES = {"input": 2.0, "cache_write": 2.5, "cache_read": 0.1, "output": 10.0}


def without_held_out(full: Reads) -> Reads:
    def held_out(row: shapes.ClaimRow) -> bool:
        return row.state in ("paid", "denied") and row.submitted_date >= HELD_OUT_FROM

    def claim(claim_id: str) -> shapes.ClaimDetail:
        detail = full.claim(claim_id)
        if held_out(detail):
            raise not_found(f"Claim {claim_id}")
        return detail

    return dataclasses.replace(full, claims=lambda: [r for r in full.claims() if not held_out(r)], claim=claim)


def set_up(folder: Path, bulletin: dict[str, str], data: Path, config: Path) -> Reads:
    db = folder / "claims.db"
    cli.main(["--data", str(data), "--payers", str(config / "payers.yaml"), "--db", str(db)])
    conn = sqlite3.connect(db, check_same_thread=False)
    repo, store = Repository(conn), ProposalStore(conn)
    files, outcomes = RuleFiles(config / "rules", data / "payers"), repo.all(Outcome)
    rules = load_payers(files.rules, files.documents, {o.claim_id: o.remark for o in outcomes})
    payers = PayerService(repo.all(Payer), rules, store)
    active = [r.active for r in rules.values()]
    claims = ClaimService(
        repo.all(Claim), outcomes, repo.all(Visit), repo.all(Authorization), active, payers, WorkStore(conn)
    )
    proposals = ProposalService(claims, payers, store, files, folder, lambda f: rules)
    document = SourceDocument(
        document_id=f"{bulletin['payer_id']}_uploaded",
        kind=DocumentKind.BULLETIN,
        payer_id=bulletin["payer_id"],
        title=bulletin["title"],
        text=bulletin["text"],
    )
    add = {
        "type": "modifier_required",
        "settings": {"service": "T1005", "modifier": "U5", "when": "always"},
        "effective_from": "2026-11-01",
        "effective_to": None,
        "quote": bulletin["quote"],
    }
    given = rules[document.payer_id].active
    reading = read_document(document, given, lambda _: json.dumps({"adds": [add], "ends": [], "unsupported": []}))
    proposals.save_reading(document, given, reading)
    return without_held_out(reads(claims, payers, proposals))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", type=int, nargs="*", help="numbers of the cases to ask, from 1")
    parser.add_argument("--out", type=Path, required=True, help="where to write every answer and lookup (JSON)")
    args = parser.parse_args(argv)
    if not has_key():
        sys.exit("NOT RUN: ANTHROPIC_API_KEY is not set.")
    config = Path("config")
    spec = yaml.safe_load((config / "assistant_cases.yaml").read_text(encoding="utf-8"))
    used: Counter[str] = Counter()
    calls: list[Any] = []

    def model(request: Request) -> Reply:
        reply = ask_claude(request)
        used.update(reply.usage)
        calls.extend([b["name"], b["input"]] for b in reply.content if b["type"] == "tool_use")
        return reply

    report = []
    with tempfile.TemporaryDirectory() as folder:
        readable = set_up(Path(folder), spec["bulletin"], Path("../data"), config)
        for number, case in enumerate(spec["cases"], 1):
            if args.only and number not in args.only:
                continue
            calls.clear()
            texts, result = _ask(case, readable, model)
            problems = [f"lacks {p}" for p in case.get("has", []) if not re.search(p, texts)]
            problems += [f"has {p}" for p in case.get("lacks", []) if re.search(p, texts)]
            cost = sum(used[kind] * price for kind, price in PRICES.items()) / 1e6
            print(f"\n=== {number}. {' / '.join(case['ask'])}\nexpect: {case['expect']}\n{texts}")
            print(f"sources: {[r.label for r in result.sources] if result else None}")
            print(f"{'ok' if not problems else problems}   cost so far ${cost:.3f}")
            report.append({"number": number, **case, "answer": texts, "calls": list(calls), "problems": problems})
            args.out.write_text(json.dumps({"cost": cost, "cases": report}, indent=1, default=str), encoding="utf-8")


def _ask(case: dict[str, Any], readable: Reads, model: Any) -> tuple[str, Answer | None]:
    messages: list[dict[str, str]] = []
    result: Answer | None = None
    for question in case["ask"]:
        messages.append({"role": "user", "text": question})
        ask = Ask.model_validate({"messages": messages, "claim_id": case.get("claim")})
        try:
            result = asyncio.run(answer(ask, readable, model))
        except ModelError as e:
            return f"ERROR {e.code}: {e}", None
        messages.append({"role": "assistant", "text": result.text})
    return "\n---\n".join(m["text"] for m in messages if m["role"] == "assistant"), result
