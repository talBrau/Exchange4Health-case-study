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
from starlette.exceptions import HTTPException

from claimcheck.domain import Authorization, Claim, Outcome, Payer, Visit
from claimcheck.rules import load_payers
from claimcheck.service import ClaimService, PayerService, ServiceError, shapes
from claimcheck.storage import Repository, WorkStore


def create_app(conn: sqlite3.Connection, rules_dir: Path, documents_dir: Path) -> FastAPI:
    repo = Repository(conn)
    outcomes = repo.all(Outcome)
    rules = load_payers(rules_dir, documents_dir, {o.claim_id: o.remark for o in outcomes})
    payers = PayerService(repo.all(Payer), rules)
    claims = ClaimService(
        repo.all(Claim), outcomes, repo.all(Visit), repo.all(Authorization), rules, payers, WorkStore(conn)
    )
    app = FastAPI(title="Claims check")
    app.include_router(routes(claims, payers), prefix="/api")
    _errors_as_in_contract(app)
    return app


def routes(claims: ClaimService, payers: PayerService) -> APIRouter:
    """All `async` and never waiting, so requests run one at a time and an edit cannot meet another halfway."""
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
    args = parser.parse_args(argv)
    if not args.db.exists():
        sys.exit(f"{args.db} not found. Run `uv run ingest` first.")
    # The server may run routes on another thread than this one, but only one at a time.
    conn = sqlite3.connect(args.db, check_same_thread=False)
    uvicorn.run(create_app(conn, args.rules, args.data / "payers"), port=args.port)
