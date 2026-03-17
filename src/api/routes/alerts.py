"""Leakage alert API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
import uuid

from src.db.session import get_db
from src.db.models import LeakageAlert

router = APIRouter()


class AlertResponse(BaseModel):
    id: str
    alert_type: str
    severity: str
    title: str
    description: Optional[str]
    leakage_amount: Optional[float]
    annualized_impact: Optional[float]
    status: str
    recommended_action: Optional[str]
    confidence: Optional[float]
    created_at: str


class AlertSummary(BaseModel):
    total_alerts: int
    total_leakage: float
    by_severity: dict[str, int]
    by_type: dict[str, int]


@router.get("/", response_model=list[AlertResponse])
async def list_alerts(
    severity: Optional[str] = Query(None, description="Filter by severity"),
    status: Optional[str] = Query(None, description="Filter by status"),
    alert_type: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """List leakage alerts with filtering."""
    query = select(LeakageAlert).order_by(LeakageAlert.annualized_impact.desc().nullslast())

    if severity:
        query = query.where(LeakageAlert.severity == severity)
    if status:
        query = query.where(LeakageAlert.status == status)
    if alert_type:
        query = query.where(LeakageAlert.alert_type == alert_type)

    query = query.limit(limit)
    result = await db.execute(query)
    alerts = result.scalars().all()

    return [
        AlertResponse(
            id=str(a.id),
            alert_type=a.alert_type,
            severity=a.severity,
            title=a.title,
            description=a.description,
            leakage_amount=float(a.leakage_amount) if a.leakage_amount else None,
            annualized_impact=float(a.annualized_impact) if a.annualized_impact else None,
            status=a.status,
            recommended_action=a.recommended_action,
            confidence=float(a.confidence) if a.confidence else None,
            created_at=a.created_at.isoformat(),
        )
        for a in alerts
    ]


@router.get("/summary", response_model=AlertSummary)
async def alert_summary(db: AsyncSession = Depends(get_db)):
    """Aggregate summary of all open leakage alerts."""
    # Total count and leakage
    totals = await db.execute(
        select(
            func.count(LeakageAlert.id),
            func.coalesce(func.sum(LeakageAlert.leakage_amount), 0),
        ).where(LeakageAlert.status == "open")
    )
    row = totals.one()
    total_count, total_leakage = int(row[0]), float(row[1])

    # By severity
    sev_result = await db.execute(
        select(LeakageAlert.severity, func.count())
        .where(LeakageAlert.status == "open")
        .group_by(LeakageAlert.severity)
    )
    by_severity = {row[0]: row[1] for row in sev_result.all()}

    # By type
    type_result = await db.execute(
        select(LeakageAlert.alert_type, func.count())
        .where(LeakageAlert.status == "open")
        .group_by(LeakageAlert.alert_type)
    )
    by_type = {row[0]: row[1] for row in type_result.all()}

    return AlertSummary(
        total_alerts=total_count,
        total_leakage=total_leakage,
        by_severity=by_severity,
        by_type=by_type,
    )


@router.patch("/{alert_id}/status")
async def update_alert_status(
    alert_id: str,
    new_status: str = Query(..., description="New status: investigating, confirmed, dismissed, recovered"),
    resolution_note: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Update an alert's status (for the investigation workflow)."""
    valid = {"investigating", "confirmed", "dismissed", "recovered"}
    if new_status not in valid:
        raise HTTPException(400, f"Invalid status. Must be one of: {valid}")

    result = await db.execute(
        update(LeakageAlert)
        .where(LeakageAlert.id == uuid.UUID(alert_id))
        .values(status=new_status, resolution_note=resolution_note)
        .returning(LeakageAlert.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(404, "Alert not found")

    return {"id": alert_id, "status": new_status, "message": "Alert updated"}
