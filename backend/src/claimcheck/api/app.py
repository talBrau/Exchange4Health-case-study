"""`uv run api`: serves context/api.md on http://localhost:8000. Run `uv run ingest` first."""

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Annotated

import uvicorn
from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.types import Receive, Scope, Send

from claimcheck.api.assistant import assistant_routes
from claimcheck.api.demo import start_demo
from claimcheck.authoring import ModelError, read_document
from claimcheck.authoring.claude import ask_claude
from claimcheck.authoring.reader import Model
from claimcheck.domain import Authorization, Claim, Outcome, Payer, Visit
from claimcheck.rules import PayerRules, RuleError, RuleFiles, load_payers
from claimcheck.service import ClaimService, PayerService, ProposalService, ServiceError, model_error, shapes
from claimcheck.storage import ProposalStore, Repository, WorkStore


def create_app(conn: sqlite3.Connection, committed: RuleFiles, work_dir: Path, model: Model = ask_claude) -> FastAPI:
    """`work_dir`: where approved rules are written. `committed` is only read."""
    repo, store = Repository(conn), ProposalStore(conn)
    outcomes = repo.all(Outcome)

    def load(files: RuleFiles) -> dict[str, PayerRules]:
        return load_payers(files.rules, files.documents, {o.claim_id: o.remark for o in outcomes})

    files = rules_in_use(committed, work_dir, store.approved_count())
    rules = load(files)
    payers = PayerService(repo.all(Payer), rules, store)
    claims = ClaimService(
        repo.all(Claim),
        outcomes,
        repo.all(Visit),
        repo.all(Authorization),
        [r.active for r in rules.values()],
        payers,
        WorkStore(conn),
    )
    proposals = ProposalService(claims, payers, store, files, work_dir, load)
    app = FastAPI(title="Claims check")
    app.include_router(routes(claims, payers, proposals, model), prefix="/api")
    app.include_router(assistant_routes(claims, payers, proposals), prefix="/api")
    _errors_as_in_contract(app)
    return app


def demo_app(reset: bool, committed: RuleFiles, data: Path, model: Model) -> FastAPI:
    """`create_app` on the demo's database, plus `POST /api/demo/reset`: back to the demo's start, no restart."""
    current: list[tuple[sqlite3.Connection, FastAPI]] = []

    def begin(reset: bool) -> None:
        for conn, _ in current:
            conn.close()
        db = start_demo(reset, committed, data)
        conn = sqlite3.connect(db, check_same_thread=False)
        current[:] = [(conn, create_app(conn, committed, db.with_suffix(".rules"), model))]

    begin(reset)
    app = FastAPI(title="Claims check (demo)")

    @app.post("/api/demo/reset", status_code=204)
    async def reset_demo() -> None:
        begin(True)

    async def serve(scope: Scope, receive: Receive, send: Send) -> None:
        await current[0][1](scope, receive, send)

    app.mount("/", serve)
    return app


def rules_in_use(committed: RuleFiles, work_dir: Path, approved: int) -> RuleFiles:
    """The committed rules, unless a proposal was approved or a demo started: see `rules/files.py`."""
    folder = work_dir / str(approved)
    if folder.exists():
        return RuleFiles.in_folder(folder)
    if approved:
        raise RuleError(f"{folder} is missing: it holds the rules approved in this database")
    return committed


def routes(claims: ClaimService, payers: PayerService, proposals: ProposalService, model: Model) -> APIRouter:
    """All `async` and never waiting, so requests run one at a time and an edit cannot meet another halfway.
    Only `add_bulletin` waits, for the model, and holds nothing the others change meanwhile."""
    router = APIRouter()

    @router.get("/claims")
    async def list_claims(filters: Annotated[shapes.ClaimFilters, Query()]) -> shapes.ClaimPage:
        return claims.page(filters)

    @router.get("/agencies")
    async def agencies() -> list[str]:
        return claims.agencies()

    @router.get("/claims/{claim_id}")
    async def claim(claim_id: str) -> shapes.ClaimDetail:
        return claims.detail(claim_id)

    @router.patch("/claims/{claim_id}")
    async def edit(claim_id: str, body: shapes.ClaimEdit) -> shapes.ClaimChange:
        return claims.edit(claim_id, body.changes())

    @router.post("/claims/{claim_id}/suggestions/{suggestion_id}")
    async def act(claim_id: str, suggestion_id: str, body: shapes.SuggestionAction) -> shapes.ClaimChange:
        return claims.act(claim_id, suggestion_id, body.action)

    @router.post("/claims/{claim_id}/submit")
    async def submit(claim_id: str, body: shapes.Submit) -> shapes.ClaimDetail:
        return claims.submit(claim_id, body.confirm_with_findings)

    @router.get("/payers")
    async def list_payers() -> list[shapes.PayerSummary]:
        return payers.all()

    @router.get("/payers/{payer_id}")
    async def payer(payer_id: str) -> shapes.PayerDetail:
        return payers.detail(payer_id)

    @router.get("/documents/{document_id}")
    async def document(document_id: str) -> shapes.PayerDocument:
        return payers.document(document_id)

    @router.post("/bulletins", status_code=201)
    async def add_bulletin(body: shapes.NewBulletin) -> shapes.NewProposal:
        document, rule_set = proposals.start_reading(body)
        try:
            reading = await run_in_threadpool(read_document, document, rule_set, model)
        except ModelError as e:
            raise model_error(e) from e
        finally:
            proposals.stop_reading(document)
        return proposals.save_reading(document, rule_set, reading)

    @router.get("/proposals")
    async def list_proposals(filters: Annotated[shapes.ProposalFilters, Query()]) -> list[shapes.ProposalSummary]:
        return proposals.all(filters.status)

    @router.get("/proposals/{proposal_id}")
    async def proposal(proposal_id: str) -> shapes.Proposal:
        return proposals.detail(proposal_id)

    @router.post("/proposals/{proposal_id}/decision")
    async def decide(proposal_id: str, body: shapes.Decide) -> shapes.DecisionResult:
        if isinstance(body, shapes.Approve):
            return proposals.approve(proposal_id)
        return proposals.reject(proposal_id)

    return router


def _errors_as_in_contract(app: FastAPI) -> None:
    def error(status: int, code: str, message: str) -> JSONResponse:
        return JSONResponse({"error": {"code": code, "message": message}}, status)

    @app.exception_handler(ServiceError)
    async def refused(_: Request, e: ServiceError) -> JSONResponse:
        return error(e.status, e.code, e.message)

    @app.exception_handler(RequestValidationError)
    async def unreadable(_: Request, e: RequestValidationError) -> JSONResponse:
        problems = [f"{'.'.join(str(part) for part in x['loc'][1:])}: {x['msg']}" for x in e.errors()]
        return error(422, "invalid_request", "; ".join(problems))

    @app.exception_handler(HTTPException)
    async def no_such_route(_: Request, e: HTTPException) -> JSONResponse:
        return error(e.status_code, "not_found" if e.status_code == 404 else "http_error", str(e.detail))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("claims.db"), help="made by `uv run ingest`")
    parser.add_argument("--data", type=Path, default=Path("../data"), help="data pack folder")
    parser.add_argument("--rules", type=Path, default=Path("config/rules"), help="rules folder")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--demo", action="store_true", help="own database, all payers before their bulletins")
    parser.add_argument("--reset", action="store_true", help="with --demo: back to its start")
    args = parser.parse_args(argv)
    committed = RuleFiles(args.rules, args.data / "payers")
    if args.demo:
        uvicorn.run(demo_app(args.reset, committed, args.data, ask_claude), port=args.port)
        return
    if args.reset:
        parser.error("--reset needs --demo")
    if not args.db.exists():
        sys.exit(f"{args.db} not found. Run `uv run ingest` first.")
    # The server may run routes on another thread than this one, but only one at a time.
    conn = sqlite3.connect(args.db, check_same_thread=False)
    uvicorn.run(create_app(conn, committed, args.db.with_suffix(".rules"), ask_claude), port=args.port)
