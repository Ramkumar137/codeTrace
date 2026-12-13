"""Pydantic request and response schemas for the CodeTrace AI Agent."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    section: Literal[
        "summary",
        "overview",
        "pipeline",
        "audit",
        "repairs",
        "execution",
        "verification",
        "evidence",
        "cells",
    ] = "summary"
    finding_id: str | None = Field(default=None, max_length=200)
    cell_index: int | None = Field(default=None, ge=0)
    execution_id: str | None = Field(default=None, max_length=200)
    pair_id: str | None = Field(default=None, max_length=200)
    allow_external_inference: bool = False


class AgentProactiveRequest(BaseModel):
    allow_external_inference: bool = False
    max_recommendations: int = Field(default=5, ge=1, le=10)


class AgentProposeRepairRequest(BaseModel):
    finding_id: str | None = Field(default=None, max_length=200)
    cell_index: int | None = Field(default=None, ge=0)
    instruction: str | None = Field(default=None, max_length=1500)
    allow_external_inference: bool = False


class AgentProposalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]


class AgentEvidenceCitation(BaseModel):
    source_type: str
    reference: str
    snippet: str = ""


class AgentAskResponse(BaseModel):
    interaction_id: str
    notebook_id: str
    section: str
    question: str
    answer: str
    referenced_cells: list[int] = Field(default_factory=list)
    referenced_finding_ids: list[str] = Field(default_factory=list)
    referenced_node_ids: list[str] = Field(default_factory=list)
    evidence_citations: list[AgentEvidenceCitation] = Field(default_factory=list)
    grounding_status: Literal["evidence_grounded", "insufficient_evidence"] = "evidence_grounded"
    limitations: list[str] = Field(default_factory=list)
    suggested_next_action: str = ""
    provider_status: Literal["huggingface", "openai_compatible", "deterministic_fallback"]
    model: str
    external_inference_used: bool
    notice: str | None = None


class AgentRecommendation(BaseModel):
    priority: Literal["high", "medium", "low"]
    category: Literal["confirmed_source_finding", "potential_risk", "general_best_practice"]
    title: str
    explanation: str
    affected_cells: list[int] = Field(default_factory=list)
    related_finding_id: str | None = None
    suggested_action: str
    evidence_basis: str


class AgentProactiveResponse(BaseModel):
    notebook_id: str
    summary: str
    recommendations: list[AgentRecommendation] = Field(default_factory=list)
    provider_status: Literal["huggingface", "openai_compatible", "deterministic_fallback"]
    model: str
    external_inference_used: bool
    limitations: list[str] = Field(default_factory=list)
    notice: str | None = None


class AgentCellChange(BaseModel):
    cell_index: int = Field(ge=0)
    original_code: str
    corrected_code: str


class AgentRepairProposalResponse(BaseModel):
    proposal_id: str
    notebook_id: str
    status: Literal["pending_approval", "approved", "rejected"]
    finding_id: str | None = None
    affected_cells: list[int] = Field(default_factory=list)
    cell_changes: list[AgentCellChange] = Field(default_factory=list)
    original_code: str
    corrected_code: str
    explanation: str
    modifications_summary: str
    expected_leakage_effect: str
    remaining_risks: list[str] = Field(default_factory=list)
    approval_required: bool = True
    validation: dict[str, Any]
    corrected_notebook_id: str | None = None
    provider_status: Literal["huggingface", "openai_compatible", "deterministic_fallback"]
    model: str
    external_inference_used: bool
    notice: str | None = None
