"""AI Clause Explainer API routes — LLM-powered contract interpretation."""

import uuid
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.session import get_db
from src.db.models import Clause, Contract
from src.explainer.service import ClauseExplainerService
from src.common.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


# ── Schemas ────────────────────────────────────────────────

class ExplainRequest(BaseModel):
    clause_id: str
    force_refresh: bool = False


class ExplainResponse(BaseModel):
    clause_id: str
    clause_type: str
    raw_text: str
    plain_english: str
    risks: list[dict]
    recommended_action: str
    confidence: float
    model_used: str
    cached: bool


class FollowUpRequest(BaseModel):
    clause_id: str
    question: str


class FollowUpResponse(BaseModel):
    clause_id: str
    question: str
    answer: str
    model_used: str


class BulkExplainResponse(BaseModel):
    contract_id: str
    total_clauses: int
    explained: int
    results: list[ExplainResponse]


# ── Routes ─────────────────────────────────────────────────

@router.post("/clause", response_model=ExplainResponse)
async def explain_clause(
    request: ExplainRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Generate a plain-English explanation of a contract clause using AI.

    This is the core "Explain this clause in plain English" feature.
    Results are cached in the database for performance.
    """
    # Fetch clause
    result = await db.execute(
        select(Clause).where(Clause.id == uuid.UUID(request.clause_id))
    )
    clause = result.scalar_one_or_none()
    if not clause:
        raise HTTPException(404, "Clause not found")

    # Check cache (unless force refresh)
    if clause.plain_english and not request.force_refresh:
        logger.info("Returning cached explanation", clause_id=request.clause_id)
        return ExplainResponse(
            clause_id=str(clause.id),
            clause_type=clause.clause_type,
            raw_text=clause.raw_text,
            plain_english=clause.plain_english,
            risks=clause.extracted_data.get("risks", []),
            recommended_action=clause.extracted_data.get("recommended_action", ""),
            confidence=float(clause.confidence or 0.0),
            model_used=clause.explanation_model or "cached",
            cached=True,
        )

    # Generate fresh explanation via LLM
    explainer = ClauseExplainerService()

    # Get contract context for richer explanation
    contract = None
    if clause.contract_id:
        contract_result = await db.execute(
            select(Contract).where(Contract.id == clause.contract_id)
        )
        contract = contract_result.scalar_one_or_none()

    explanation = await explainer.explain_clause(
        clause_text=clause.raw_text,
        clause_type=clause.clause_type,
        contract_title=contract.title if contract else None,
        extracted_data=clause.extracted_data or {},
    )

    # Cache the result in the database
    update_data = {
        "plain_english": explanation["plain_english"],
        "explanation_model": explanation["model_used"],
        "explained_at": datetime.now(timezone.utc),
    }
    # Merge risks and action into extracted_data
    merged_data = dict(clause.extracted_data or {})
    merged_data["risks"] = explanation["risks"]
    merged_data["recommended_action"] = explanation["recommended_action"]
    update_data["extracted_data"] = merged_data

    await db.execute(
        update(Clause).where(Clause.id == clause.id).values(**update_data)
    )

    logger.info(
        "Clause explained",
        clause_id=request.clause_id,
        model=explanation["model_used"],
    )

    return ExplainResponse(
        clause_id=str(clause.id),
        clause_type=clause.clause_type,
        raw_text=clause.raw_text,
        plain_english=explanation["plain_english"],
        risks=explanation["risks"],
        recommended_action=explanation["recommended_action"],
        confidence=explanation["confidence"],
        model_used=explanation["model_used"],
        cached=False,
    )


@router.post("/followup", response_model=FollowUpResponse)
async def ask_followup(
    request: FollowUpRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Ask a follow-up question about a specific clause.

    Examples:
    - "Can they charge us retroactively?"
    - "What happens if we miss the renewal deadline?"
    - "Is this clause enforceable in California?"
    - "What's the worst-case financial exposure?"
    """
    result = await db.execute(
        select(Clause).where(Clause.id == uuid.UUID(request.clause_id))
    )
    clause = result.scalar_one_or_none()
    if not clause:
        raise HTTPException(404, "Clause not found")

    explainer = ClauseExplainerService()
    answer = await explainer.answer_followup(
        clause_text=clause.raw_text,
        clause_type=clause.clause_type,
        question=request.question,
        extracted_data=clause.extracted_data or {},
        existing_explanation=clause.plain_english,
    )

    logger.info(
        "Follow-up answered",
        clause_id=request.clause_id,
        question=request.question[:80],
    )

    return FollowUpResponse(
        clause_id=str(clause.id),
        question=request.question,
        answer=answer["answer"],
        model_used=answer["model_used"],
    )


@router.post("/contract/{contract_id}/bulk", response_model=BulkExplainResponse)
async def explain_all_clauses(
    contract_id: str,
    force_refresh: bool = Query(False),
    db: AsyncSession = Depends(get_db),
):
    """
    Generate plain-English explanations for ALL clauses in a contract.

    Used at ingestion time or for batch processing. Results are cached.
    """
    # Verify contract exists
    contract = (await db.execute(
        select(Contract).where(Contract.id == uuid.UUID(contract_id))
    )).scalar_one_or_none()
    if not contract:
        raise HTTPException(404, "Contract not found")

    # Get all clauses
    clauses = (await db.execute(
        select(Clause)
        .where(Clause.contract_id == uuid.UUID(contract_id))
        .order_by(Clause.page_number)
    )).scalars().all()

    if not clauses:
        raise HTTPException(404, "No clauses found for this contract")

    explainer = ClauseExplainerService()
    results = []

    for clause in clauses:
        # Skip if already explained (unless forced)
        if clause.plain_english and not force_refresh:
            results.append(ExplainResponse(
                clause_id=str(clause.id),
                clause_type=clause.clause_type,
                raw_text=clause.raw_text,
                plain_english=clause.plain_english,
                risks=clause.extracted_data.get("risks", []),
                recommended_action=clause.extracted_data.get("recommended_action", ""),
                confidence=float(clause.confidence or 0.0),
                model_used=clause.explanation_model or "cached",
                cached=True,
            ))
            continue

        # Generate explanation
        explanation = await explainer.explain_clause(
            clause_text=clause.raw_text,
            clause_type=clause.clause_type,
            contract_title=contract.title,
            extracted_data=clause.extracted_data or {},
        )

        # Cache
        merged_data = dict(clause.extracted_data or {})
        merged_data["risks"] = explanation["risks"]
        merged_data["recommended_action"] = explanation["recommended_action"]

        await db.execute(
            update(Clause).where(Clause.id == clause.id).values(
                plain_english=explanation["plain_english"],
                explanation_model=explanation["model_used"],
                explained_at=datetime.now(timezone.utc),
                extracted_data=merged_data,
            )
        )

        results.append(ExplainResponse(
            clause_id=str(clause.id),
            clause_type=clause.clause_type,
            raw_text=clause.raw_text,
            plain_english=explanation["plain_english"],
            risks=explanation["risks"],
            recommended_action=explanation["recommended_action"],
            confidence=explanation["confidence"],
            model_used=explanation["model_used"],
            cached=False,
        ))

    return BulkExplainResponse(
        contract_id=contract_id,
        total_clauses=len(clauses),
        explained=len(results),
        results=results,
    )
