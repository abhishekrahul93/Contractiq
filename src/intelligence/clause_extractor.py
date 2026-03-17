"""
Contract Clause Extraction Service.

Uses pattern matching (MVP) and transformer-based NER (production) to
identify and extract key commercial terms from contract text.

Clause types detected:
- pricing: Unit prices, fee schedules, rate cards
- escalation: Annual price increases, CPI adjustments
- penalty: SLA penalties, late delivery fees, breach remedies
- renewal: Auto-renewal terms, notice periods
- volume_discount: Tiered pricing, volume thresholds
- termination: Exit clauses, termination fees
- payment: Payment terms, net days, invoicing schedule
- warranty: Warranty periods, coverage limits
- liability: Liability caps, indemnification
- confidentiality: NDA terms, data handling
"""

import re
import uuid
from typing import Optional
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Clause
from src.common.logging import get_logger

logger = get_logger(__name__)


# ── Pattern-based extraction (MVP) ─────────────────────────
# These regex patterns catch the most common commercial clause structures.
# In production, replace with fine-tuned DeBERTa/LayoutLMv3 model.

CLAUSE_PATTERNS = {
    "escalation": [
        r"(?i)(annual\s+(?:adjustment|increase|escalation).*?(?:percent|%|CPI).*?\.)",
        r"(?i)((?:fees?|prices?|rates?)\s+shall\s+(?:be\s+)?(?:increased?|adjusted?).*?(?:per\s+annum|annually|each\s+year).*?\.)",
        r"(?i)((?:escalat\w+|increas\w+)\s+by\s+(?:the\s+)?(?:greater|lesser)\s+of.*?\.)",
    ],
    "renewal": [
        r"(?i)((?:automatically|auto)\s*-?\s*renew\w*.*?(?:unless|until|except).*?\.)",
        r"(?i)((?:renewal|renew)\s+(?:term|period).*?(?:notice|written).*?\.)",
        r"(?i)((?:written\s+notice\s+of\s+(?:non-renewal|termination|cancellation)).*?(?:days?|months?).*?\.)",
    ],
    "penalty": [
        r"(?i)((?:service\s+(?:level|credit)|SLA|uptime).*?(?:credit|penalty|remedy).*?\.)",
        r"(?i)((?:fail(?:ure|s)\s+to\s+(?:meet|achieve|maintain)).*?(?:credit|penalty|liquidated).*?\.)",
        r"(?i)((?:liquidated\s+damages?|penalty|penalt\w+).*?(?:percent|%|\$|amount).*?\.)",
    ],
    "pricing": [
        r"(?i)((?:service\s+fees?|license\s+fees?|subscription\s+fees?|unit\s+price).*?(?:\$[\d,.]+|(?:per|each)\s+\w+).*?\.)",
        r"(?i)((?:pricing|rates?|fees?)\s+(?:set\s+forth|specified|listed)\s+in\s+(?:Exhibit|Schedule|Appendix).*?\.)",
    ],
    "volume_discount": [
        r"(?i)((?:volume\s+discount|tiered\s+pricing|quantity\s+discount).*?(?:threshold|minimum|exceed).*?\.)",
        r"(?i)((?:aggregate\s+purchases?\s+exceed).*?(?:discount|rebate|credit).*?\.)",
    ],
    "termination": [
        r"(?i)((?:terminat\w+).*?(?:for\s+(?:cause|convenience)|(?:upon|with)\s+(?:notice|written)).*?\.)",
        r"(?i)((?:early\s+termination|termination\s+fee).*?(?:\$|percent|%|remaining).*?\.)",
    ],
    "payment": [
        r"(?i)((?:payment\s+(?:terms?|due|shall\s+be)).*?(?:net\s+\d+|days?\s+(?:of|from|after)).*?\.)",
        r"(?i)((?:invoic\w+).*?(?:monthly|quarterly|annually|upon\s+(?:delivery|completion)).*?\.)",
    ],
}

# Value extraction patterns
VALUE_PATTERNS = {
    "percentage": r"(\d+(?:\.\d+)?)\s*(?:percent|%)",
    "dollar_amount": r"\$\s*([\d,]+(?:\.\d{2})?)",
    "days": r"(\d+)\s*(?:calendar\s+)?days?",
    "months": r"(\d+)\s*months?",
    "units": r"(\d[\d,]*)\s*units?",
}


class ClauseExtractorService:
    """Extract commercial clauses from contract text."""

    def __init__(self, use_ml_model: bool = False) -> None:
        """
        Initialize the clause extractor.

        Args:
            use_ml_model: If True, load the fine-tuned transformer model.
                         If False, use pattern matching (MVP mode).
        """
        self.use_ml = use_ml_model
        self._model = None

        if use_ml_model:
            self._load_model()

    def _load_model(self) -> None:
        """Load the fine-tuned NER model for clause extraction."""
        try:
            from transformers import pipeline
            from src.common.config import get_settings

            settings = get_settings()
            self._model = pipeline(
                "token-classification",
                model=settings.ner_model_path,
                aggregation_strategy="simple",
            )
            logger.info("NER model loaded", model_path=settings.ner_model_path)
        except Exception as e:
            logger.warning("Failed to load NER model, falling back to patterns", error=str(e))
            self.use_ml = False

    async def extract_clauses(
        self,
        text: str,
        sections: list[dict],
        contract_id: uuid.UUID,
        db: AsyncSession,
    ) -> list[Clause]:
        """
        Extract all commercial clauses from contract text.

        Returns list of Clause ORM objects saved to the database.
        """
        if self.use_ml and self._model:
            raw_clauses = self._extract_with_model(text)
        else:
            raw_clauses = self._extract_with_patterns(text)

        # Create Clause records
        clause_objects = []
        for raw in raw_clauses:
            extracted_values = self._extract_values(raw["text"])

            clause = Clause(
                contract_id=contract_id,
                clause_type=raw["type"],
                raw_text=raw["text"],
                start_offset=raw.get("start"),
                end_offset=raw.get("end"),
                extracted_data=extracted_values,
                confidence=Decimal(str(raw.get("confidence", 0.80))),
            )
            db.add(clause)
            clause_objects.append(clause)

        await db.flush()

        logger.info(
            "Clauses extracted",
            contract_id=str(contract_id),
            total=len(clause_objects),
            by_type={t: sum(1 for c in clause_objects if c.clause_type == t)
                     for t in set(c.clause_type for c in clause_objects)},
        )

        return clause_objects

    def _extract_with_patterns(self, text: str) -> list[dict]:
        """MVP: Extract clauses using regex patterns."""
        found = []
        seen_spans = set()

        for clause_type, patterns in CLAUSE_PATTERNS.items():
            for pattern in patterns:
                for match in re.finditer(pattern, text):
                    span = (match.start(), match.end())
                    # Avoid overlapping extractions
                    if any(
                        s[0] <= span[0] <= s[1] or s[0] <= span[1] <= s[1]
                        for s in seen_spans
                    ):
                        continue

                    seen_spans.add(span)
                    matched_text = match.group(1) if match.groups() else match.group(0)

                    # Extend to sentence boundaries
                    extended = self._extend_to_sentences(text, match.start(), match.end())

                    found.append({
                        "type": clause_type,
                        "text": extended.strip(),
                        "start": match.start(),
                        "end": match.end(),
                        "confidence": 0.78,  # Pattern match confidence
                    })

        return found

    def _extract_with_model(self, text: str) -> list[dict]:
        """Production: Extract clauses using fine-tuned NER model."""
        if not self._model:
            return self._extract_with_patterns(text)

        # Chunk text for model (max 512 tokens)
        chunks = self._chunk_text(text, max_chars=1500)
        found = []

        for chunk_offset, chunk_text in chunks:
            entities = self._model(chunk_text)
            for entity in entities:
                found.append({
                    "type": entity["entity_group"].lower().replace("-", "_"),
                    "text": entity["word"],
                    "start": chunk_offset + entity["start"],
                    "end": chunk_offset + entity["end"],
                    "confidence": round(entity["score"], 4),
                })

        return found

    @staticmethod
    def _extract_values(text: str) -> dict:
        """Extract structured values (amounts, dates, percentages) from clause text."""
        values = {}

        for value_type, pattern in VALUE_PATTERNS.items():
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                cleaned = [m.replace(",", "") for m in matches]
                values[value_type] = cleaned if len(cleaned) > 1 else cleaned[0]

        return values

    @staticmethod
    def _extend_to_sentences(text: str, start: int, end: int) -> str:
        """Extend a match to full sentence boundaries."""
        # Find sentence start (look back for period/newline)
        sent_start = start
        while sent_start > 0 and text[sent_start - 1] not in ".!?\n":
            sent_start -= 1

        # Find sentence end
        sent_end = end
        while sent_end < len(text) and text[sent_end] not in ".!?\n":
            sent_end += 1
        if sent_end < len(text):
            sent_end += 1  # Include the period

        return text[sent_start:sent_end]

    @staticmethod
    def _chunk_text(text: str, max_chars: int = 1500) -> list[tuple[int, str]]:
        """Split text into overlapping chunks for model inference."""
        chunks = []
        stride = max_chars - 200  # 200 char overlap

        for i in range(0, len(text), stride):
            chunk = text[i : i + max_chars]
            chunks.append((i, chunk))
            if i + max_chars >= len(text):
                break

        return chunks
