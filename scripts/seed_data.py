"""
Synthetic Data Generator for ContractIQ.

Generates realistic contracts, billing records, and injected leakage
scenarios for testing and demo purposes.

Usage:
    python -m scripts.seed_data --contracts 50 --months 24
"""

import argparse
import random
import uuid
from datetime import date, timedelta
from decimal import Decimal

from faker import Faker
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.db.models import Base, Customer, Contract, Clause, BillingRecord, LeakageAlert
from src.common.config import get_settings

fake = Faker()
Faker.seed(42)
random.seed(42)

# ── Company templates ──────────────────────────────────────

INDUSTRIES = ["SaaS", "Telecom", "Healthcare", "Manufacturing", "Financial Services", "Real Estate"]
TIERS = ["enterprise", "mid-market", "standard"]

CONTRACT_TYPES = [
    ("Master Service Agreement", "MSA"),
    ("SaaS License Agreement", "SaaS"),
    ("Cloud Infrastructure Agreement", "Cloud"),
    ("Supply Agreement", "Supply"),
    ("Professional Services Agreement", "PSA"),
    ("Maintenance & Support Agreement", "Support"),
]

CLAUSE_TEMPLATES = {
    "escalation": [
        (
            "The Service Fees shall be subject to an annual adjustment on each anniversary "
            "of the Effective Date, increasing by the greater of (i) {pct} percent ({pct}%) "
            "per annum or (ii) the percentage increase in the Consumer Price Index for All "
            "Urban Consumers (CPI-U) for the twelve (12) month period preceding the anniversary.",
            lambda: {"pct": random.choice([2, 3, 4, 5])},
        ),
    ],
    "renewal": [
        (
            "This Agreement shall automatically renew for successive twelve (12) month periods "
            "unless either party provides written notice of non-renewal at least {days} days "
            "prior to expiration. Upon renewal, fees shall increase by no less than {pct}% "
            "over the immediately preceding Term.",
            lambda: {"days": random.choice([30, 60, 90, 120]), "pct": random.choice([3, 5, 7, 10])},
        ),
    ],
    "penalty": [
        (
            "Provider guarantees a monthly uptime of {uptime}%. Failure to meet this SLA "
            "entitles Customer to a credit equal to {credit_pct}% of monthly fees for each "
            "full 1% below target, up to {max_pct}% of monthly fees. Customer must request "
            "credits within {days} days.",
            lambda: {
                "uptime": random.choice(["99.5", "99.9", "99.95"]),
                "credit_pct": random.choice([5, 10, 15]),
                "max_pct": random.choice([20, 25, 30]),
                "days": 30,
            },
        ),
    ],
    "pricing": [
        (
            "The license fee for the initial Term shall be ${amount:,.2f} per {unit} per month, "
            "as set forth in the Order Form attached hereto as Exhibit A.",
            lambda: {
                "amount": round(random.uniform(15, 200), 2),
                "unit": random.choice(["user", "seat", "instance", "unit"]),
            },
        ),
    ],
    "volume_discount": [
        (
            "Buyer shall receive a retroactive discount of {pct}% on all units purchased "
            "during any calendar quarter in which aggregate purchases exceed {threshold:,} units. "
            "The discount shall be applied as a credit in the following quarter.",
            lambda: {
                "pct": random.choice([5, 7, 10, 12, 15]),
                "threshold": random.choice([1000, 2500, 5000, 10000]),
            },
        ),
    ],
    "payment": [
        (
            "All invoices are due and payable within {days} days of the invoice date. "
            "Late payments shall accrue interest at the rate of {rate}% per month.",
            lambda: {"days": random.choice([15, 30, 45, 60]), "rate": random.choice([1.0, 1.5, 2.0])},
        ),
    ],
    "termination": [
        (
            "Either party may terminate this Agreement for convenience upon {days} days "
            "written notice. In the event of early termination by Customer, Customer shall "
            "pay a termination fee equal to {pct}% of the remaining contract value.",
            lambda: {"days": random.choice([30, 60, 90]), "pct": random.choice([25, 50, 75])},
        ),
    ],
}


def generate_customers(session: Session, count: int = 30) -> list[Customer]:
    """Generate realistic customer records."""
    customers = []
    for _ in range(count):
        c = Customer(
            name=fake.company(),
            external_id=f"CRM-{fake.unique.random_int(10000, 99999)}",
            industry=random.choice(INDUSTRIES),
            tier=random.choice(TIERS),
        )
        session.add(c)
        customers.append(c)
    session.flush()
    return customers


def generate_contracts(
    session: Session,
    customers: list[Customer],
    count: int = 50,
) -> list[Contract]:
    """Generate contracts with realistic terms."""
    contracts = []
    for _ in range(count):
        customer = random.choice(customers)
        ct = random.choice(CONTRACT_TYPES)
        start = fake.date_between(start_date="-3y", end_date="-6m")
        duration = random.choice([12, 24, 36])
        end = start + timedelta(days=duration * 30)

        contract = Contract(
            customer_id=customer.id,
            title=f"{ct[0]} — {customer.name}",
            contract_type=ct[1],
            status="active" if end > date.today() else "expired",
            effective_date=start,
            expiration_date=end,
            total_value=Decimal(str(round(random.uniform(50000, 2000000), 2))),
            processing_status="completed",
            health_score=Decimal(str(round(random.uniform(40, 95), 2))),
        )
        session.add(contract)
        contracts.append(contract)

    session.flush()
    return contracts


def generate_clauses(session: Session, contracts: list[Contract]) -> list[Clause]:
    """Generate extracted clauses for each contract."""
    all_clauses = []

    for contract in contracts:
        # Each contract gets 3-7 clause types
        clause_types = random.sample(list(CLAUSE_TEMPLATES.keys()), k=random.randint(3, min(7, len(CLAUSE_TEMPLATES))))

        for ctype in clause_types:
            template, params_fn = random.choice(CLAUSE_TEMPLATES[ctype])
            params = params_fn()
            text = template.format(**params)

            # Build extracted_data from params
            extracted = {}
            for k, v in params.items():
                if k in ("pct", "credit_pct", "max_pct", "rate"):
                    extracted["percentage"] = str(v)
                elif k in ("amount",):
                    extracted["dollar_amount"] = str(v)
                elif k in ("days",):
                    extracted["days"] = str(v)
                elif k in ("threshold",):
                    extracted["units"] = str(v)

            clause = Clause(
                contract_id=contract.id,
                clause_type=ctype,
                raw_text=text,
                page_number=random.randint(1, 15),
                extracted_data=extracted,
                confidence=Decimal(str(round(random.uniform(0.75, 0.98), 4))),
            )
            session.add(clause)
            all_clauses.append(clause)

    session.flush()
    return all_clauses


def generate_billing(
    session: Session,
    contracts: list[Contract],
    months: int = 24,
) -> list[BillingRecord]:
    """Generate billing records with intentional leakage scenarios."""
    records = []

    for contract in contracts:
        if not contract.effective_date:
            continue

        base_rate = round(random.uniform(20, 150), 2)
        quantity = random.randint(10, 500)

        # Decide leakage scenario for this contract
        leakage_type = random.choice([
            "none", "none", "pricing_drift", "missed_escalation", "none",
        ])

        for month_offset in range(months):
            inv_date = contract.effective_date + timedelta(days=30 * month_offset)
            if inv_date > date.today():
                break

            rate = base_rate
            if leakage_type == "pricing_drift":
                rate = base_rate * random.uniform(0.88, 0.95)  # Underbilling
            elif leakage_type == "missed_escalation" and month_offset > 12:
                rate = base_rate  # Should have escalated but didn't

            record = BillingRecord(
                customer_id=contract.customer_id,
                contract_id=contract.id,
                invoice_number=f"INV-{fake.unique.random_int(100000, 999999)}",
                invoice_date=inv_date,
                due_date=inv_date + timedelta(days=30),
                line_item=f"Service — {contract.title[:50]}",
                product_code=f"PRD-{random.randint(100, 999)}",
                quantity=Decimal(str(quantity)),
                unit_price=Decimal(str(round(rate, 2))),
                total_amount=Decimal(str(round(rate * quantity, 2))),
                payment_status=random.choice(["paid", "paid", "paid", "overdue"]),
                source_system="synthetic_erp",
            )
            session.add(record)
            records.append(record)

    session.flush()
    return records


def seed_database(num_contracts: int = 50, num_months: int = 24) -> None:
    """Main function to seed the database with synthetic data."""
    settings = get_settings()
    engine = create_engine(settings.database_url_sync)

    with Session(engine) as session:
        print(f"Generating {num_contracts} contracts with {num_months} months of billing...")

        customers = generate_customers(session, count=max(30, num_contracts // 2))
        print(f"  Created {len(customers)} customers")

        contracts = generate_contracts(session, customers, count=num_contracts)
        print(f"  Created {len(contracts)} contracts")

        clauses = generate_clauses(session, contracts)
        print(f"  Created {len(clauses)} clauses")

        billing = generate_billing(session, contracts, months=num_months)
        print(f"  Created {len(billing)} billing records")

        session.commit()
        print("Database seeded successfully!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed ContractIQ with synthetic data")
    parser.add_argument("--contracts", type=int, default=50, help="Number of contracts")
    parser.add_argument("--months", type=int, default=24, help="Months of billing history")
    args = parser.parse_args()

    seed_database(num_contracts=args.contracts, num_months=args.months)
