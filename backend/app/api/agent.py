"""CodeTrace AI Agent API router."""

from fastapi import APIRouter, Header, HTTPException

from backend.app.api.deps import (
    authorized_notebook,
    get_ai_agent,
    get_execution_store,
    require_access_token,
)
from backend.app.models.agent import (
    AgentAskRequest,
    AgentAskResponse,
    AgentProactiveRequest,
    AgentProactiveResponse,
    AgentProposalDecisionRequest,
    AgentProposeRepairRequest,
    AgentRepairProposalResponse,
)
from backend.app.agents.ai_agent import AgentProposalError, AgentRateLimitError
from backend.app.services.notebook_parser import NotebookParseError
from backend.app.services.repair_engine import RepairError

router = APIRouter(tags=["agent"])


@router.get("/api/notebooks/{notebook_id}/agent/status")
async def get_agent_status(
    notebook_id: str,
    authorization: str | None = Header(default=None),
):
    """Return AI configuration metadata (no secrets) and saved agent state for this notebook."""
    token = require_access_token(authorization)
    notebook = authorized_notebook(notebook_id, token)
    original_id = (
        notebook["original_notebook_id"]
        if notebook["notebook_type"] == "corrected"
        else notebook_id
    )
    store = get_execution_store()
    agent = get_ai_agent()
    used_requests = store.count_agent_requests(original_id)
    return {
        "ai": agent.config.public_status(),
        "requests_used": used_requests,
        "requests_remaining": max(0, agent.config.max_requests_per_notebook - used_requests),
        "proposals": store.list_agent_proposals(original_id, token) or [],
        "recent_interactions": store.list_agent_interactions(original_id, token) or [],
    }


@router.post(
    "/api/notebooks/{notebook_id}/agent/ask",
    response_model=AgentAskResponse,
)
async def ask_agent(
    notebook_id: str,
    request: AgentAskRequest,
    authorization: str | None = Header(default=None),
):
    """Answer an evidence-grounded question about the uploaded notebook."""
    token = require_access_token(authorization)
    notebook = authorized_notebook(notebook_id, token)
    original_id = (
        notebook["original_notebook_id"]
        if notebook["notebook_type"] == "corrected"
        else notebook_id
    )
    agent = get_ai_agent()
    try:
        return await agent.ask(original_id, token, request)
    except AgentRateLimitError as error:
        raise HTTPException(
            status_code=429,
            detail={"code": "agent_rate_limit_exceeded", "message": str(error)},
        ) from error
    except (ValueError, NotebookParseError) as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "agent_context_error", "message": str(error)},
        ) from error


@router.post(
    "/api/notebooks/{notebook_id}/agent/proactive",
    response_model=AgentProactiveResponse,
)
async def get_proactive_suggestions(
    notebook_id: str,
    request: AgentProactiveRequest | None = None,
    authorization: str | None = Header(default=None),
):
    """Generate prioritized, notebook-specific recommendations from static & dataset context."""
    token = require_access_token(authorization)
    notebook = authorized_notebook(notebook_id, token)
    original_id = (
        notebook["original_notebook_id"]
        if notebook["notebook_type"] == "corrected"
        else notebook_id
    )
    agent = get_ai_agent()
    try:
        return await agent.proactive_recommendations(
            original_id, token, request or AgentProactiveRequest()
        )
    except (ValueError, NotebookParseError) as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "agent_proactive_error", "message": str(error)},
        ) from error


@router.post(
    "/api/notebooks/{notebook_id}/agent/propose-repair",
    response_model=AgentRepairProposalResponse,
)
async def propose_ai_repair(
    notebook_id: str,
    request: AgentProposeRepairRequest,
    authorization: str | None = Header(default=None),
):
    """Generate and validate a candidate cell-level correction awaiting human approval."""
    token = require_access_token(authorization)
    notebook = authorized_notebook(notebook_id, token)
    original_id = (
        notebook["original_notebook_id"]
        if notebook["notebook_type"] == "corrected"
        else notebook_id
    )
    agent = get_ai_agent()
    try:
        return await agent.propose_repair(original_id, token, request)
    except AgentRateLimitError as error:
        raise HTTPException(
            status_code=429,
            detail={"code": "agent_rate_limit_exceeded", "message": str(error)},
        ) from error
    except (AgentProposalError, RepairError, NotebookParseError, ValueError) as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "agent_proposal_failed", "message": str(error)},
        ) from error


@router.post(
    "/api/notebooks/{notebook_id}/agent/proposals/{proposal_id}/decide",
)
async def decide_ai_repair_proposal(
    notebook_id: str,
    proposal_id: str,
    request: AgentProposalDecisionRequest,
    authorization: str | None = Header(default=None),
):
    """Explicitly approve or reject an AI repair proposal; approval writes a separate notebook."""
    token = require_access_token(authorization)
    notebook = authorized_notebook(notebook_id, token)
    original_id = (
        notebook["original_notebook_id"]
        if notebook["notebook_type"] == "corrected"
        else notebook_id
    )
    agent = get_ai_agent()
    try:
        proposal, corrected_bytes, corrected_filename = agent.decide_repair_proposal(
            original_id, proposal_id, token, request
        )
    except (AgentProposalError, RepairError) as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "agent_decision_failed", "message": str(error)},
        ) from error

    corrected_id = proposal.get("corrected_notebook_id")
    return {
        "status": "success",
        "proposal": proposal,
        "corrected_notebook_id": corrected_id,
        "corrected_filename": corrected_filename,
        "download_path": (
            f"/api/notebooks/{original_id}/artifacts/notebooks/{corrected_id}"
            if corrected_id
            else None
        ),
    }
