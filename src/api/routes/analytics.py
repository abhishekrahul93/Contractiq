"""Analytics and reporting API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.session import get_db
from src.db.models import LeakageAlert, Contract, Clause

router = APIRouter()


@router.get("/leakage-by-category")
async def leakage_by_category(db: AsyncSession = Depends(get_db)):
    """Leakage amounts grouped by alert type."""
    result = await db.execute(
        select(
            LeakageAlert.alert_type,
            func.count(LeakageAlert.id).label("count"),
            func.sum(LeakageAlert.leakage_amount).label("total_leakage"),
            func.sum(LeakageAlert.annualized_impact).label("annual_impact"),
            func.avg(LeakageAlert.recovery_probability).label("avg_recovery"),
        )
        .where(LeakageAlert.status != "dismissed")
        .group_by(LeakageAlert.alert_type)
        .order_by(func.sum(LeakageAlert.annualized_impact).desc())
    )
    return [
        {
            "category": row.alert_type,
            "alert_count": row.count,
            "total_leakage": float(row.total_leakage or 0),
            "annual_impact": float(row.annual_impact or 0),
            "avg_recovery_probability": round(float(row.avg_recovery or 0), 4),
        }
        for row in result.all()
    ]


@router.get("/leakage-trend")
async def leakage_trend(
    months: int = Query(12, ge=1, le=36),
    db: AsyncSession = Depends(get_db),
):
    """Monthly leakage trend over time."""
    result = await db.execute(
        select(
            func.date_trunc("month", LeakageAlert.created_at).label("month"),
            func.count(LeakageAlert.id).label("count"),
            func.sum(LeakageAlert.leakage_amount).label("total"),
        )
        .where(LeakageAlert.status != "dismissed")
        .group_by(func.date_trunc("month", LeakageAlert.created_at))
        .order_by(func.date_trunc("month", LeakageAlert.created_at))
        .limit(months)
    )
    return [
        {
            "month": row.month.isoformat() if row.month else None,
            "alert_count": row.count,
            "total_leakage": float(row.total or 0),
        }
        for row in result.all()
    ]


@router.get("/contract-health")
async def contract_health_overview(db: AsyncSession = Depends(get_db)):
    """Overview of contract portfolio health."""
    total = (await db.execute(select(func.count(Contract.id)))).scalar() or 0
    active = (await db.execute(
        select(func.count(Contract.id)).where(Contract.status == "active")
    )).scalar() or 0

    with_alerts = (await db.execute(
        select(func.count(func.distinct(LeakageAlert.contract_id)))
        .where(LeakageAlert.status == "open")
    )).scalar() or 0

    total_clauses = (await db.execute(select(func.count(Clause.id)))).scalar() or 0
    avg_health = (await db.execute(
        select(func.avg(Contract.health_score)).where(Contract.health_score.isnot(None))
    )).scalar()

    return {
        "total_contracts": total,
        "active_contracts": active,
        "contracts_with_alerts": with_alerts,
        "total_clauses_extracted": total_clauses,
        "avg_health_score": round(float(avg_health or 0), 2),
    }


@router.get("/top-leakage-customers")
async def top_leakage_customers(
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Top customers by total detected leakage."""
    result = await db.execute(text("""
        SELECT
            cu.name AS customer_name,
            COUNT(la.id) AS alert_count,
            COALESCE(SUM(la.leakage_amount), 0) AS total_leakage,
            COALESCE(SUM(la.annualized_impact), 0) AS annual_impact
        FROM leakage_alerts la
        JOIN contracts c ON la.contract_id = c.id
        JOIN customers cu ON c.customer_id = cu.id
        WHERE la.status != 'dismissed'
        GROUP BY cu.id, cu.name
        ORDER BY total_leakage DESC
        LIMIT :limit
    """).bindparams(limit=limit))

    return [
        {
            "customer_name": row.customer_name,
            "alert_count": row.alert_count,
            "total_leakage": float(row.total_leakage),
            "annual_impact": float(row.annual_impact),
        }
        for row in result.all()
    ]
