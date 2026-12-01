"""`POST /assistant`: the only route that talks to the assistant."""

from fastapi import APIRouter

from claimcheck.assistant import Answer, Ask, Reads, answer
from claimcheck.assistant.chat import Model
from claimcheck.assistant.claude import ask_claude
from claimcheck.authoring import ModelError
from claimcheck.service import ClaimService, PayerService, ProposalService, ServiceError

ERRORS = {
    "no_key": (503, "The AI has no API key. Set ANTHROPIC_API_KEY in the environment and start the app again."),
    "refused": (502, "The AI refused to answer this. Ask it in another way."),
    "cut_off": (502, "The AI did not finish its answer. Ask something narrower."),
    "timeout": (504, "The AI did not answer in time. Try again."),
    "unavailable": (502, "The AI could not be reached. Try again later."),
}


def reads(claims: ClaimService, payers: PayerService, proposals: ProposalService) -> Reads:
    return Reads(
        claims=claims.rows,
        claim=claims.detail,
        authorizations=claims.authorizations,
        units_left=claims.units_left,
        payers=payers.all,
        payer=payers.detail,
        document=payers.document,
        proposals=proposals.all,
        proposal=proposals.detail,
    )


def assistant_routes(
    claims: ClaimService, payers: PayerService, proposals: ProposalService, model: Model = ask_claude
) -> APIRouter:
    router, readable = APIRouter(), reads(claims, payers, proposals)

    @router.post("/assistant")
    async def ask_assistant(body: Ask) -> Answer:
        try:
            return await answer(body, readable, model)
        except ModelError as e:
            status, message = ERRORS[e.code]
            raise ServiceError(status, e.code, message) from e

    return router
