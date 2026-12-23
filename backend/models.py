"""Pydantic models for the BriefBuddy API contract.

The analysis-result shape is the contract shared by the LangGraph
agents, the REST/WebSocket API and the frontend:

    {title, summary, features: [str],
     requirements: [{id, type, status, title, detail, evidence}],
     questions:    [{id, requirementId, kind, question, options, answer}],
     tech:         [{area, choice, reason}],
     counts:       {confirmed, unclear, missing},
     source, model?}
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

RequirementType = Literal[
    "confirmed", "unclear", "missing", "assumed", "out_of_scope",
    "contradictory", "suggested",
]
ReviewStatus = Literal[
    "Pending", "Accepted", "Rejected", "Modified", "Deferred", "Approved",
]
Role = Literal["owner", "editor", "viewer"]


class AnalyzeRequest(BaseModel):
    """POST /api/analyze body (also the WebSocket message shape)."""

    request: str = ""


class Requirement(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    type: RequirementType
    status: str = "pending"  # legacy workflow field (backward compat)
    # Human review classification, separate from `type` and `status`.
    review_status: ReviewStatus = "Pending"
    reviewStatus: ReviewStatus = "Pending"
    version: int = 1
    versions: list[dict[str, Any]] = Field(default_factory=list)
    source: str = "deterministic"  # "gemini" | "deterministic"
    title: str
    detail: str = ""
    evidence: str = ""


class Question(BaseModel):
    id: str
    requirementId: str
    kind: Literal["unclear", "missing", "assumed", "contradictory", "suggested"]
    question: str
    options: list[str] = Field(default_factory=list)
    answer: str = ""


class TechRecommendation(BaseModel):
    area: str
    choice: str
    reason: str = ""


class Counts(BaseModel):
    confirmed: int = 0
    unclear: int = 0
    missing: int = 0
    assumed: int = 0
    out_of_scope: int = 0
    contradictory: int = 0
    suggested: int = 0


class AnalysisResult(BaseModel):
    title: str
    summary: str = ""
    features: list[str] = Field(default_factory=list)
    requirements: list[Requirement] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    tech: list[TechRecommendation] = Field(default_factory=list)
    counts: Counts = Field(default_factory=Counts)
    debate: dict[str, Any] = Field(default_factory=dict)
    dependencies: dict[str, Any] = Field(default_factory=dict)
    risk: dict[str, Any] = Field(default_factory=dict)
    source: str = ""
    source_type: str = "deterministic"  # "gemini" | "deterministic" | "mixed"
    model: Optional[str] = None
    agent_sources: dict[str, str] = Field(default_factory=dict)
    llm: dict[str, Any] = Field(default_factory=dict)


class LedgerEntry(BaseModel):
    index: int
    ts: str
    action: str
    detail: str = ""
    prevHash: str
    hash: str


class Project(BaseModel):
    """A saved BriefBuddy project.

    Extra fields are allowed so the frontend can round-trip its own
    state (answers, approvals, notes…) through PUT /api/projects/{id}
    without the backend dropping anything.
    """

    model_config = ConfigDict(extra="allow")

    id: str
    title: str = "Untitled project"
    request: str = ""
    summary: str = ""
    features: list[str] = Field(default_factory=list)
    requirements: list[dict[str, Any]] = Field(default_factory=list)
    questions: list[dict[str, Any]] = Field(default_factory=list)
    tech: list[dict[str, Any]] = Field(default_factory=list)
    counts: dict[str, Any] = Field(default_factory=dict)
    debate: dict[str, Any] = Field(default_factory=dict)
    dependencies: dict[str, Any] = Field(default_factory=dict)
    risk: dict[str, Any] = Field(default_factory=dict)
    source: str = ""
    model: Optional[str] = None
    ledger: list[dict[str, Any]] = Field(default_factory=list)
    createdAt: str = ""
    updatedAt: str = ""


class LedgerVerifyRequest(BaseModel):
    ledger: list[dict[str, Any]] = Field(default_factory=list)


class LedgerVerifyResult(BaseModel):
    valid: bool
    checked: int
    brokenAt: int


class PdfRequest(BaseModel):
    """POST /api/brief/pdf body — a full project dict."""

    project: dict[str, Any] = Field(default_factory=dict)


class QaRequest(BaseModel):
    """POST /api/qa body — question grounded in a project/brief."""

    project: dict[str, Any] = Field(default_factory=dict)
    question: str = ""


class ScopeCreepRequest(BaseModel):
    """POST /api/scope-creep body — new message vs approved baseline."""

    project: dict[str, Any] = Field(default_factory=dict)
    message: str = ""


class WhatIfRequest(BaseModel):
    """POST /api/what-if body — toggled scope changes."""

    project: dict[str, Any] = Field(default_factory=dict)
    selected: list[str] = Field(default_factory=list)


# ------------------------------------------------------------- platform

class RegisterRequest(BaseModel):
    email: str = ""
    password: str = ""
    name: str = ""


class LoginRequest(BaseModel):
    email: str = ""
    password: str = ""


class RefreshRequest(BaseModel):
    refresh_token: str = ""


class LogoutRequest(BaseModel):
    refresh_token: str = ""


class MemberInviteRequest(BaseModel):
    email: str = ""
    role: Role = "viewer"


class RequirementReviewRequest(BaseModel):
    status: ReviewStatus = "Pending"
    edited_text: str = ""
    reviewer: str = ""


class DiscoverySessionRequest(BaseModel):
    domain: str = "other"
    project_id: Optional[str] = None
    analysis: Optional[dict[str, Any]] = None
    project: Optional[dict[str, Any]] = None
    literacy: str = "plain"
    use_gemini: bool = True


class DiscoveryAnswerRequest(BaseModel):
    question_id: str = ""
    answer: str = ""
