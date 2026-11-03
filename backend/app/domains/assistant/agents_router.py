"""Mission agent API (BE-035..BE-037, decision 0011). Results are labelled suggestions; nothing here
changes a finding, a mapping or an import."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.tenancy import TenantContext, current_context, get_scoped, scoped
from app.domains.access.permissions import Cap, require
from app.domains.ai.provider import ProviderError
from app.domains.assistant import missions
from app.domains.assistant.models import AgentRun
from app.domains.audit import service as audit
from app.domains.ingestion.models import ImportBatch
from app.domains.rules.models import CheckRun, Finding

router = APIRouter(prefix="/api/agents", tags=["agents"])


class AgentRunOut(BaseModel):
    id: uuid.UUID
    kind: str
    subject_id: uuid.UUID | None
    provider: str
    result: dict[str, Any]
    tools_used: list[str]
    created_at: datetime
    stale: bool = False  # triage: a newer check run exists


def _out(r: AgentRun, stale: bool = False) -> AgentRunOut:
    return AgentRunOut(id=r.id, kind=r.kind, subject_id=r.subject_id, provider=r.provider, result=r.result,
                       tools_used=r.tools_used, created_at=r.created_at, stale=stale)


def _latest(session: Session, ctx: TenantContext, kind: str, subject: uuid.UUID | None = None) -> AgentRun | None:
    q = scoped(AgentRun, ctx).where(AgentRun.kind == kind, AgentRun.dismissed.is_(False))
    if subject is not None:
        q = q.where(AgentRun.subject_id == subject)
    return session.scalar(q.order_by(AgentRun.created_at.desc()).limit(1))


def _run(session: Session, ctx: TenantContext, kind: str, subject: uuid.UUID | None) -> AgentRun:
    try:
        r = missions.run(session, ctx, kind, subject)
    except ProviderError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    session.commit()
    return r


def _latest_check_run(session: Session, ctx: TenantContext) -> uuid.UUID | None:
    return session.scalar(scoped(CheckRun, ctx).where(CheckRun.status == "succeeded")
                          .order_by(CheckRun.created_at.desc()).with_only_columns(CheckRun.id).limit(1))


@router.post("/investigation/{finding_id}", response_model=AgentRunOut)
def investigate(finding_id: uuid.UUID, ctx: TenantContext = Depends(require(Cap.VIEW_FINDINGS)),
                session: Session = Depends(get_session)):
    """FR-44: draft a root cause and approver note for a finding. Nothing is proposed."""
    get_scoped(session, Finding, finding_id, ctx)
    return _out(_run(session, ctx, "investigation", finding_id))


@router.get("/investigation/{finding_id}", response_model=AgentRunOut | None)
def latest_investigation(finding_id: uuid.UUID, ctx: TenantContext = Depends(require(Cap.VIEW_FINDINGS)),
                         session: Session = Depends(get_session)):
    get_scoped(session, Finding, finding_id, ctx)
    r = _latest(session, ctx, "investigation", finding_id)
    return _out(r) if r else None


@router.post("/triage", response_model=AgentRunOut)
def triage(ctx: TenantContext = Depends(require(Cap.VIEW_FINDINGS)), session: Session = Depends(get_session)):
    """FR-45: group, flag likely false alarms and order the open findings of the latest check run."""
    return _out(_run(session, ctx, "triage", _latest_check_run(session, ctx)))


@router.get("/triage", response_model=AgentRunOut | None)
def latest_triage(ctx: TenantContext = Depends(require(Cap.VIEW_FINDINGS)), session: Session = Depends(get_session)):
    r = _latest(session, ctx, "triage")
    return _out(r, stale=r.subject_id != _latest_check_run(session, ctx)) if r else None


@router.post("/onboarding/{import_id}", response_model=AgentRunOut)
def onboard(import_id: uuid.UUID, ctx: TenantContext = Depends(require(Cap.MANAGE_DATA)),
            session: Session = Depends(get_session)):
    """FR-46: map an uploaded file, test it and iterate. Only the admin applies the mapping and commits."""
    get_scoped(session, ImportBatch, import_id, ctx)
    return _out(_run(session, ctx, "onboarding", import_id))


@router.get("/onboarding/{import_id}", response_model=AgentRunOut | None)
def latest_onboarding(import_id: uuid.UUID, ctx: TenantContext = Depends(require(Cap.MANAGE_DATA)),
                      session: Session = Depends(get_session)):
    get_scoped(session, ImportBatch, import_id, ctx)
    r = _latest(session, ctx, "onboarding", import_id)
    return _out(r) if r else None


@router.post("/runs/{run_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss(run_id: uuid.UUID, ctx: TenantContext = Depends(current_context), session: Session = Depends(get_session)):
    """Hide a suggestion. It stays in the history; nothing it suggested had been applied."""
    r = session.scalar(scoped(AgentRun, ctx).where(AgentRun.id == run_id))
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    r.dismissed = True
    audit.record(session, org_id=ctx.org_id, actor_id=ctx.user_id, action="agent.run_dismissed", entity="agent_run",
                 entity_id=r.id, payload={"kind": r.kind})
    session.commit()
