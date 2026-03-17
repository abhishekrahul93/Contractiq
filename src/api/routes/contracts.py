"""Contract management API routes."""

import hashlib
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.session import get_db
from src.db.models import Contract, Customer, Clause
from src.common.logging import get_logger
from src.ingestion.pipeline import process_contract_async

logger = get_logger(__name__)
router = APIRouter()


# ── Schemas ────────────────────────────────────────────────

class ContractResponse(BaseModel):
    id: str
    title: str
    customer_name: Optional[str] = None
    contract_type: Optional[str] = None
    status: str
    processing_status: str
    effective_date: Optional[str] = None
    expiration_date: Optional[str] = None
    total_value: Optional[float] = None
    health_score: Optional[float] = None
    clause_count: int = 0
    created_at: str


class ContractListResponse(BaseModel):
    contracts: list[ContractResponse]
    total: int
    page: int
    per_page: int


class ContractUploadResponse(BaseModel):
    id: str
    title: str
    processing_status: str
    message: str


# ── Routes ─────────────────────────────────────────────────

@router.post("/upload", response_model=ContractUploadResponse, status_code=201)
async def upload_contract(
    file: UploadFile = File(...),
    customer_name: Optional[str] = Query(None, description="Customer name to associate"),
    contract_type: Optional[str] = Query(None, description="Type: MSA, SaaS, Supply, etc."),
    db: AsyncSession = Depends(get_db),
):
    """Upload a contract document (PDF or DOCX) for AI processing."""

    # Validate file type
    allowed_types = {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.content_type}. Use PDF or DOCX.")

    # Read file and compute hash for deduplication
    content = await file.read()
    file_hash = hashlib.sha256(content).hexdigest()

    # Check for duplicate
    existing = await db.execute(select(Contract).where(Contract.file_hash == file_hash))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="This contract has already been uploaded (duplicate detected).")

    # Resolve or create customer
    customer_id = None
    if customer_name:
        result = await db.execute(select(Customer).where(Customer.name == customer_name))
        customer = result.scalar_one_or_none()
        if not customer:
            customer = Customer(name=customer_name)
            db.add(customer)
            await db.flush()
        customer_id = customer.id

    # Create contract record
    contract = Contract(
        title=file.filename or "Untitled Contract",
        customer_id=customer_id,
        contract_type=contract_type,
        file_hash=file_hash,
        processing_status="queued",
    )
    db.add(contract)
    await db.flush()

    logger.info("Contract uploaded", contract_id=str(contract.id), filename=file.filename)

    # Trigger async processing (in production, this queues to Celery/Redis)
    # For MVP, we process inline
    await process_contract_async(contract.id, content, file.content_type or "", db)

    return ContractUploadResponse(
        id=str(contract.id),
        title=contract.title,
        processing_status=contract.processing_status,
        message="Contract uploaded and queued for AI processing.",
    )


@router.get("/", response_model=ContractListResponse)
async def list_contracts(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None),
    customer_name: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List contracts with pagination and filtering."""
    query = select(Contract).order_by(Contract.created_at.desc())

    if status:
        query = query.where(Contract.status == status)

    # Count total
    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    # Paginate
    query = query.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(query)
    contracts = result.scalars().all()

    items = []
    for c in contracts:
        clause_count = (await db.execute(
            select(func.count()).where(Clause.contract_id == c.id)
        )).scalar() or 0

        items.append(ContractResponse(
            id=str(c.id),
            title=c.title,
            contract_type=c.contract_type,
            status=c.status,
            processing_status=c.processing_status,
            effective_date=str(c.effective_date) if c.effective_date else None,
            expiration_date=str(c.expiration_date) if c.expiration_date else None,
            total_value=float(c.total_value) if c.total_value else None,
            health_score=float(c.health_score) if c.health_score else None,
            clause_count=clause_count,
            created_at=c.created_at.isoformat(),
        ))

    return ContractListResponse(contracts=items, total=total, page=page, per_page=per_page)


@router.get("/{contract_id}")
async def get_contract(contract_id: str, db: AsyncSession = Depends(get_db)):
    """Get full contract details with extracted clauses."""
    result = await db.execute(
        select(Contract).where(Contract.id == uuid.UUID(contract_id))
    )
    contract = result.scalar_one_or_none()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")

    clauses_result = await db.execute(
        select(Clause).where(Clause.contract_id == contract.id).order_by(Clause.page_number)
    )
    clauses = clauses_result.scalars().all()

    return {
        "id": str(contract.id),
        "title": contract.title,
        "status": contract.status,
        "processing_status": contract.processing_status,
        "health_score": float(contract.health_score) if contract.health_score else None,
        "clauses": [
            {
                "id": str(cl.id),
                "type": cl.clause_type,
                "raw_text": cl.raw_text,
                "extracted_data": cl.extracted_data,
                "confidence": float(cl.confidence) if cl.confidence else None,
                "plain_english": cl.plain_english,
                "page_number": cl.page_number,
            }
            for cl in clauses
        ],
    }
