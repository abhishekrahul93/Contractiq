"""
Contract Document Ingestion Pipeline.

Handles: PDF text extraction, DOCX parsing, OCR for scanned documents,
and text pre-processing for downstream NLP.
"""

import io
import hashlib
from typing import Optional

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.common.logging import get_logger
from src.db.models import Contract

logger = get_logger(__name__)


class DocumentExtractor:
    """Extract text from PDF and DOCX contract documents."""

    @staticmethod
    def extract_pdf(content: bytes) -> dict:
        """Extract text from a PDF file using PyMuPDF."""
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(stream=content, filetype="pdf")
            pages = []
            full_text = []

            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("text")
                pages.append({
                    "page_number": page_num + 1,
                    "text": text.strip(),
                    "char_count": len(text),
                })
                full_text.append(text)

            doc.close()

            combined = "\n\n".join(full_text)

            # If very little text extracted, likely a scanned doc — try OCR
            if len(combined.strip()) < 100 and len(doc) > 0:
                logger.info("Low text content detected, attempting OCR")
                return DocumentExtractor._ocr_pdf(content)

            return {
                "text": combined,
                "pages": pages,
                "page_count": len(pages),
                "method": "pymupdf",
                "success": True,
            }

        except Exception as e:
            logger.error("PDF extraction failed", error=str(e))
            return {"text": "", "pages": [], "page_count": 0, "method": "failed", "success": False}

    @staticmethod
    def extract_docx(content: bytes) -> dict:
        """Extract text from a DOCX file."""
        try:
            from docx import Document as DocxDocument

            doc = DocxDocument(io.BytesIO(content))
            paragraphs = []
            full_text = []

            for i, para in enumerate(doc.paragraphs):
                if para.text.strip():
                    paragraphs.append({
                        "index": i,
                        "text": para.text.strip(),
                        "style": para.style.name if para.style else None,
                    })
                    full_text.append(para.text)

            # Also extract tables
            tables = []
            for table in doc.tables:
                rows = []
                for row in table.rows:
                    rows.append([cell.text.strip() for cell in row.cells])
                tables.append(rows)

            return {
                "text": "\n\n".join(full_text),
                "paragraphs": paragraphs,
                "tables": tables,
                "page_count": None,  # DOCX doesn't have reliable page count
                "method": "python-docx",
                "success": True,
            }

        except Exception as e:
            logger.error("DOCX extraction failed", error=str(e))
            return {"text": "", "paragraphs": [], "tables": [], "method": "failed", "success": False}

    @staticmethod
    def _ocr_pdf(content: bytes) -> dict:
        """OCR fallback for scanned PDFs using Tesseract."""
        try:
            import fitz
            import pytesseract
            from PIL import Image

            doc = fitz.open(stream=content, filetype="pdf")
            pages = []
            full_text = []

            for page_num in range(len(doc)):
                page = doc[page_num]
                pix = page.get_pixmap(dpi=300)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                text = pytesseract.image_to_string(img)

                pages.append({
                    "page_number": page_num + 1,
                    "text": text.strip(),
                    "char_count": len(text),
                })
                full_text.append(text)

            doc.close()

            return {
                "text": "\n\n".join(full_text),
                "pages": pages,
                "page_count": len(pages),
                "method": "tesseract_ocr",
                "success": True,
            }

        except Exception as e:
            logger.error("OCR extraction failed", error=str(e))
            return {"text": "", "pages": [], "page_count": 0, "method": "ocr_failed", "success": False}


class TextPreprocessor:
    """Clean and normalize extracted contract text."""

    @staticmethod
    def clean(text: str) -> str:
        """Remove noise from extracted text."""
        import re

        # Remove excessive whitespace
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Remove page headers/footers patterns
        text = re.sub(r"Page \d+ of \d+", "", text)
        text = re.sub(r"CONFIDENTIAL", "", text, flags=re.IGNORECASE)
        # Normalize quotes
        text = text.replace("\u201c", '"').replace("\u201d", '"')
        text = text.replace("\u2018", "'").replace("\u2019", "'")
        # Remove control characters
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)

        return text.strip()

    @staticmethod
    def segment_sections(text: str) -> list[dict]:
        """Split contract text into logical sections."""
        import re

        # Common section header patterns in contracts
        pattern = r"(?:^|\n)(\d+\.?\s+[A-Z][A-Z\s]+|SECTION\s+\d+|ARTICLE\s+[IVXLC]+)"
        parts = re.split(pattern, text)

        sections = []
        current_title = "Preamble"

        for part in parts:
            stripped = part.strip()
            if not stripped:
                continue
            if re.match(r"^\d+\.?\s+[A-Z]|^SECTION\s+\d+|^ARTICLE\s+[IVXLC]+", stripped):
                current_title = stripped
            else:
                sections.append({
                    "title": current_title,
                    "text": stripped,
                    "char_count": len(stripped),
                })

        return sections


async def process_contract_async(
    contract_id,
    content: bytes,
    content_type: str,
    db: AsyncSession,
) -> None:
    """
    Full ingestion pipeline for a single contract.

    Steps:
    1. Extract text (PDF or DOCX)
    2. Clean and preprocess
    3. Segment into sections
    4. Run NER clause extraction
    5. Update contract record
    """
    from src.intelligence.clause_extractor import ClauseExtractorService

    logger.info("Processing contract", contract_id=str(contract_id))

    # Update status
    await db.execute(
        update(Contract).where(Contract.id == contract_id).values(processing_status="processing")
    )

    try:
        # Step 1: Extract text
        if "pdf" in content_type:
            extraction = DocumentExtractor.extract_pdf(content)
        else:
            extraction = DocumentExtractor.extract_docx(content)

        if not extraction["success"] or not extraction["text"]:
            await db.execute(
                update(Contract).where(Contract.id == contract_id).values(processing_status="failed")
            )
            logger.error("Text extraction failed", contract_id=str(contract_id))
            return

        # Step 2: Clean text
        clean_text = TextPreprocessor.clean(extraction["text"])

        # Step 3: Segment
        sections = TextPreprocessor.segment_sections(clean_text)

        # Step 4: Extract clauses via NER
        extractor = ClauseExtractorService()
        clauses = await extractor.extract_clauses(
            text=clean_text,
            sections=sections,
            contract_id=contract_id,
            db=db,
        )

        # Step 5: Update contract
        await db.execute(
            update(Contract).where(Contract.id == contract_id).values(
                processing_status="completed",
                page_count=extraction.get("page_count"),
            )
        )

        logger.info(
            "Contract processed successfully",
            contract_id=str(contract_id),
            clauses_found=len(clauses),
            pages=extraction.get("page_count"),
        )

    except Exception as e:
        logger.error("Contract processing failed", contract_id=str(contract_id), error=str(e))
        await db.execute(
            update(Contract).where(Contract.id == contract_id).values(processing_status="failed")
        )
