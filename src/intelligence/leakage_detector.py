"""
Revenue Leakage Detection Engine.

Compares extracted contract terms against actual billing data to identify
discrepancies where the company is losing money.

Detection categories:
1. Pricing drift — billed rate differs from contract rate
2. Missed escalation — annual price increase not applied
3. Penalty gap — SLA breaches occurred but no credits claimed
4. Volume discount error — discount applied without meeting threshold (or vice versa)
5. Renewal risk — approaching auto-renewal at outdated rates
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import select, func, and_, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Clause, BillingRecord, Contract, LeakageAlert, Customer
from src.common.logging import get_logger

logger = get_logger(__name__)


class LeakageDetector:
    """Detect revenue leakage by reconciling contracts against billing."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def run_full_scan(self, contract_id: Optional[uuid.UUID] = None) -> list[LeakageAlert]:
        """
        Run all detection rules against contracts.

        Args:
            contract_id: If provided, scan only this contract. Otherwise scan all active.

        Returns:
            List of newly created LeakageAlert records.
        """
        alerts: list[LeakageAlert] = []

        alerts.extend(await self.detect_pricing_drift(contract_id))
        alerts.extend(await self.detect_missed_escalations(contract_id))
        alerts.extend(await self.detect_penalty_gaps(contract_id))
        alerts.extend(await self.detect_volume_discount_errors(contract_id))
        alerts.extend(await self.detect_renewal_risks(contract_id))

        logger.info(
            "Leakage scan complete",
            contract_id=str(contract_id) if contract_id else "all",
            alerts_created=len(alerts),
            by_type={t: sum(1 for a in alerts if a.alert_type == t) for t in set(a.alert_type for a in alerts)} if alerts else {},
        )

        return alerts

    async def detect_pricing_drift(
        self, contract_id: Optional[uuid.UUID] = None
    ) -> list[LeakageAlert]:
        """
        Rule 1: Compare contract unit price vs actual billed unit price.

        Flag any case where actual billed amount is lower than the contract rate.
        """
        alerts = []

        # Get pricing clauses with extracted rates
        query = (
            select(Clause, Contract, Customer)
            .join(Contract, Clause.contract_id == Contract.id)
            .join(Customer, Contract.customer_id == Customer.id)
            .where(
                Clause.clause_type == "pricing",
                Contract.status == "active",
            )
        )
        if contract_id:
            query = query.where(Contract.id == contract_id)

        result = await self.db.execute(query)

        for clause, contract, customer in result.all():
            extracted = clause.extracted_data or {}
            contract_rate = extracted.get("dollar_amount")
            if not contract_rate:
                continue

            try:
                expected_rate = Decimal(str(contract_rate))
            except (ValueError, TypeError):
                continue

            # Get recent billing for this contract
            billing = await self.db.execute(
                select(func.avg(BillingRecord.unit_price))
                .where(
                    BillingRecord.contract_id == contract.id,
                    BillingRecord.invoice_date >= date.today() - timedelta(days=90),
                )
            )
            avg_billed = billing.scalar()

            if avg_billed and avg_billed < expected_rate:
                drift = expected_rate - avg_billed
                annual_impact = drift * 12  # Rough annualization

                alert = LeakageAlert(
                    contract_id=contract.id,
                    customer_id=customer.id,
                    clause_id=clause.id,
                    alert_type="pricing_drift",
                    severity="high" if annual_impact > 10000 else "medium",
                    title=f"Pricing drift detected — {customer.name}",
                    description=(
                        f"Contract specifies ${expected_rate}/unit but average billed rate "
                        f"over last 90 days is ${avg_billed:.2f}/unit. "
                        f"Difference: ${drift:.2f}/unit."
                    ),
                    expected_amount=expected_rate,
                    actual_amount=avg_billed,
                    leakage_amount=drift,
                    annualized_impact=annual_impact,
                    recovery_probability=Decimal("0.85"),
                    recommended_action=(
                        f"Update billing system rate from ${avg_billed:.2f} to "
                        f"${expected_rate}/unit for {customer.name}. "
                        f"Estimated annual recovery: ${annual_impact:,.2f}."
                    ),
                    detection_method="rule_based",
                    confidence=Decimal("0.90"),
                )
                self.db.add(alert)
                alerts.append(alert)

        await self.db.flush()
        return alerts

    async def detect_missed_escalations(
        self, contract_id: Optional[uuid.UUID] = None
    ) -> list[LeakageAlert]:
        """
        Rule 2: Check if annual price escalation clauses have been applied.

        Compares escalation rate from contract vs year-over-year billing changes.
        """
        alerts = []

        query = (
            select(Clause, Contract, Customer)
            .join(Contract, Clause.contract_id == Contract.id)
            .join(Customer, Contract.customer_id == Customer.id)
            .where(
                Clause.clause_type == "escalation",
                Contract.status == "active",
            )
        )
        if contract_id:
            query = query.where(Contract.id == contract_id)

        result = await self.db.execute(query)

        for clause, contract, customer in result.all():
            extracted = clause.extracted_data or {}
            escalation_pct = extracted.get("percentage")
            if not escalation_pct:
                continue

            try:
                required_increase = Decimal(str(escalation_pct)) / 100
            except (ValueError, TypeError):
                continue

            # Compare last year's avg rate vs this year's
            current_avg = await self._avg_rate(contract.id, days_back=180)
            prior_avg = await self._avg_rate(contract.id, days_back=540, days_end=180)

            if current_avg and prior_avg and prior_avg > 0:
                actual_increase = (current_avg - prior_avg) / prior_avg

                if actual_increase < required_increase * Decimal("0.9"):  # 10% tolerance
                    expected_rate = prior_avg * (1 + required_increase)
                    annual_gap = (expected_rate - current_avg) * 12

                    alert = LeakageAlert(
                        contract_id=contract.id,
                        customer_id=customer.id,
                        clause_id=clause.id,
                        alert_type="missed_escalation",
                        severity="critical" if annual_gap > 25000 else "high",
                        title=f"Missed escalation — {customer.name}",
                        description=(
                            f"Contract requires {escalation_pct}% annual escalation. "
                            f"Actual year-over-year rate change: {actual_increase * 100:.1f}%. "
                            f"Current rate: ${current_avg:.2f}, should be: ${expected_rate:.2f}."
                        ),
                        expected_amount=expected_rate,
                        actual_amount=current_avg,
                        leakage_amount=expected_rate - current_avg,
                        annualized_impact=annual_gap,
                        recovery_probability=Decimal("0.92"),
                        recommended_action=(
                            f"Apply {escalation_pct}% escalation to {customer.name} billing. "
                            f"Update rate from ${current_avg:.2f} to ${expected_rate:.2f}. "
                            f"Estimated annual recovery: ${annual_gap:,.2f}."
                        ),
                        detection_method="rule_based",
                        confidence=Decimal("0.88"),
                    )
                    self.db.add(alert)
                    alerts.append(alert)

        await self.db.flush()
        return alerts

    async def detect_penalty_gaps(
        self, contract_id: Optional[uuid.UUID] = None
    ) -> list[LeakageAlert]:
        """Rule 3: Identify SLA penalty clauses where credits were never claimed."""
        alerts = []

        query = (
            select(Clause, Contract, Customer)
            .join(Contract, Clause.contract_id == Contract.id)
            .join(Customer, Contract.customer_id == Customer.id)
            .where(
                Clause.clause_type == "penalty",
                Contract.status == "active",
            )
        )
        if contract_id:
            query = query.where(Contract.id == contract_id)

        result = await self.db.execute(query)

        for clause, contract, customer in result.all():
            # Flag penalty clauses that exist but have no corresponding
            # credit/negative billing records
            credit_count = (await self.db.execute(
                select(func.count())
                .where(
                    BillingRecord.contract_id == contract.id,
                    BillingRecord.total_amount < 0,  # Credits are negative
                )
            )).scalar() or 0

            if credit_count == 0:
                extracted = clause.extracted_data or {}
                pct = extracted.get("percentage", "unknown")

                alert = LeakageAlert(
                    contract_id=contract.id,
                    customer_id=customer.id,
                    clause_id=clause.id,
                    alert_type="penalty_gap",
                    severity="high",
                    title=f"SLA penalty never claimed — {customer.name}",
                    description=(
                        f"Contract includes penalty clause ({pct}% credit) "
                        f"but no service credits have been applied. "
                        f"Review SLA performance records to identify unclaimed credits."
                    ),
                    recovery_probability=Decimal("0.60"),
                    recommended_action=(
                        f"Audit SLA performance for {customer.name} over the past 12 months. "
                        f"File credit requests for any identified breaches within the contractual window."
                    ),
                    detection_method="rule_based",
                    confidence=Decimal("0.75"),
                )
                self.db.add(alert)
                alerts.append(alert)

        await self.db.flush()
        return alerts

    async def detect_volume_discount_errors(
        self, contract_id: Optional[uuid.UUID] = None
    ) -> list[LeakageAlert]:
        """Rule 4: Verify volume discount thresholds are met before discounts apply."""
        # Similar pattern — check volume_discount clauses against actual quantities
        return []  # TODO: Implement with actual billing quantity data

    async def detect_renewal_risks(
        self, contract_id: Optional[uuid.UUID] = None
    ) -> list[LeakageAlert]:
        """Rule 5: Flag contracts approaching auto-renewal deadlines."""
        alerts = []

        query = (
            select(Clause, Contract, Customer)
            .join(Contract, Clause.contract_id == Contract.id)
            .join(Customer, Contract.customer_id == Customer.id)
            .where(
                Clause.clause_type == "renewal",
                Contract.status == "active",
                Contract.expiration_date.isnot(None),
                Contract.expiration_date <= date.today() + timedelta(days=120),
                Contract.expiration_date > date.today(),
            )
        )
        if contract_id:
            query = query.where(Contract.id == contract_id)

        result = await self.db.execute(query)

        for clause, contract, customer in result.all():
            days_left = (contract.expiration_date - date.today()).days
            extracted = clause.extracted_data or {}
            notice_days = extracted.get("days", "90")

            alert = LeakageAlert(
                contract_id=contract.id,
                customer_id=customer.id,
                clause_id=clause.id,
                alert_type="renewal_risk",
                severity="critical" if days_left < 30 else "high" if days_left < 60 else "medium",
                title=f"Auto-renewal approaching — {customer.name} ({days_left} days)",
                description=(
                    f"Contract expires {contract.expiration_date} ({days_left} days). "
                    f"Notice period: {notice_days} days. "
                    f"Review terms and decide: renegotiate, renew, or terminate."
                ),
                recommended_action=(
                    f"Decision needed within {days_left} days for {customer.name}. "
                    f"Current contract value: ${contract.total_value or 'unknown'}. "
                    f"Review pricing escalation and market rates before renewal."
                ),
                detection_method="rule_based",
                confidence=Decimal("0.95"),
            )
            self.db.add(alert)
            alerts.append(alert)

        await self.db.flush()
        return alerts

    async def _avg_rate(
        self,
        contract_id: uuid.UUID,
        days_back: int,
        days_end: int = 0,
    ) -> Optional[Decimal]:
        """Get average billed unit price over a date range."""
        start = date.today() - timedelta(days=days_back)
        end = date.today() - timedelta(days=days_end)

        result = await self.db.execute(
            select(func.avg(BillingRecord.unit_price))
            .where(
                BillingRecord.contract_id == contract_id,
                BillingRecord.invoice_date >= start,
                BillingRecord.invoice_date <= end,
            )
        )
        return result.scalar()
