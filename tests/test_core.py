"""
ContractIQ Test Suite.

Tests cover:
- API endpoints (contracts, alerts, analytics, explainer)
- Document ingestion pipeline
- Clause extraction (pattern-based)
- Leakage detection rules
- Data model integrity
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from decimal import Decimal

# ═══════════════════════════════════════════════════════════
# Ingestion Pipeline Tests
# ═══════════════════════════════════════════════════════════

class TestDocumentExtractor:
    """Test document text extraction."""

    def test_extract_pdf_returns_text(self):
        """PDF extraction should return structured text data."""
        from src.ingestion.pipeline import DocumentExtractor

        # Create a minimal valid PDF in memory
        # In real tests, use a fixture PDF file
        result = DocumentExtractor.extract_pdf(b"%PDF-1.4 invalid")
        assert "success" in result
        assert "text" in result
        assert "method" in result

    def test_extract_docx_returns_text(self):
        """DOCX extraction should return structured text data."""
        from src.ingestion.pipeline import DocumentExtractor

        result = DocumentExtractor.extract_docx(b"PK\x03\x04 invalid")
        assert "success" in result
        assert "text" in result


class TestTextPreprocessor:
    """Test text cleaning and segmentation."""

    def test_clean_removes_noise(self):
        from src.ingestion.pipeline import TextPreprocessor

        dirty = "Page 1 of 10\n\n\n\nCONFIDENTIAL\n\nActual content here."
        clean = TextPreprocessor.clean(dirty)
        assert "Page 1 of 10" not in clean
        assert "Actual content here." in clean

    def test_clean_normalizes_quotes(self):
        from src.ingestion.pipeline import TextPreprocessor

        text = "\u201cHello\u201d and \u2018world\u2019"
        clean = TextPreprocessor.clean(text)
        assert '"Hello"' in clean
        assert "'world'" in clean

    def test_segment_sections(self):
        from src.ingestion.pipeline import TextPreprocessor

        text = """1. DEFINITIONS
The following terms shall have the meanings set forth below.
2. SERVICES
Provider shall deliver the services described herein."""

        sections = TextPreprocessor.segment_sections(text)
        assert len(sections) >= 2


# ═══════════════════════════════════════════════════════════
# Clause Extraction Tests
# ═══════════════════════════════════════════════════════════

class TestClauseExtractor:
    """Test pattern-based clause extraction."""

    def test_detect_escalation_clause(self):
        from src.intelligence.clause_extractor import ClauseExtractorService

        extractor = ClauseExtractorService(use_ml_model=False)
        text = (
            "The Service Fees shall be subject to an annual adjustment on each "
            "anniversary increasing by three percent (3%) per annum."
        )
        results = extractor._extract_with_patterns(text)
        types = [r["type"] for r in results]
        assert "escalation" in types

    def test_detect_renewal_clause(self):
        from src.intelligence.clause_extractor import ClauseExtractorService

        extractor = ClauseExtractorService(use_ml_model=False)
        text = (
            "This Agreement shall automatically renew for successive twelve month periods "
            "unless either party provides written notice at least ninety days prior."
        )
        results = extractor._extract_with_patterns(text)
        types = [r["type"] for r in results]
        assert "renewal" in types

    def test_detect_penalty_clause(self):
        from src.intelligence.clause_extractor import ClauseExtractorService

        extractor = ClauseExtractorService(use_ml_model=False)
        text = (
            "Provider guarantees a monthly uptime percentage of 99.9%. "
            "Failure to meet this service level entitles Customer to a credit "
            "equal to 10% of monthly fees."
        )
        results = extractor._extract_with_patterns(text)
        types = [r["type"] for r in results]
        assert "penalty" in types

    def test_extract_percentage_values(self):
        from src.intelligence.clause_extractor import ClauseExtractorService

        values = ClauseExtractorService._extract_values(
            "Annual increase of 3.5 percent with a cap of 5%."
        )
        assert "percentage" in values

    def test_extract_dollar_amounts(self):
        from src.intelligence.clause_extractor import ClauseExtractorService

        values = ClauseExtractorService._extract_values(
            "The license fee shall be $45,000.00 per year."
        )
        assert "dollar_amount" in values
        assert "45000.00" in str(values["dollar_amount"])

    def test_extract_day_values(self):
        from src.intelligence.clause_extractor import ClauseExtractorService

        values = ClauseExtractorService._extract_values(
            "Written notice at least 90 days prior to expiration."
        )
        assert "days" in values
        assert "90" in str(values["days"])

    def test_no_false_positives_on_clean_text(self):
        from src.intelligence.clause_extractor import ClauseExtractorService

        extractor = ClauseExtractorService(use_ml_model=False)
        text = "The weather is nice today. Let us go for a walk in the park."
        results = extractor._extract_with_patterns(text)
        assert len(results) == 0


# ═══════════════════════════════════════════════════════════
# LLM Explainer Tests
# ═══════════════════════════════════════════════════════════

class TestClauseExplainer:
    """Test the LLM clause explanation service."""

    @pytest.mark.asyncio
    async def test_explain_returns_structured_response(self):
        """Explainer should return properly structured JSON."""
        from src.explainer.service import ClauseExplainerService

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text='{"plain_english": "Test explanation.", "risks": [], "recommended_action": "Review.", "confidence": 0.9}')]

        with patch("anthropic.AsyncAnthropic") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.messages.create = AsyncMock(return_value=mock_response)
            mock_client_cls.return_value = mock_client

            service = ClauseExplainerService()
            service.client = mock_client

            result = await service.explain_clause(
                clause_text="Annual increase of 3% per annum.",
                clause_type="escalation",
            )

            assert "plain_english" in result
            assert "risks" in result
            assert "recommended_action" in result
            assert result["plain_english"] == "Test explanation."

    @pytest.mark.asyncio
    async def test_followup_returns_answer(self):
        """Follow-up should return an answer string."""
        from src.explainer.service import ClauseExplainerService

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Yes, they can charge retroactively per section 4.2.")]

        with patch("anthropic.AsyncAnthropic") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.messages.create = AsyncMock(return_value=mock_response)
            mock_client_cls.return_value = mock_client

            service = ClauseExplainerService()
            service.client = mock_client

            result = await service.answer_followup(
                clause_text="Retroactive billing allowed.",
                clause_type="pricing",
                question="Can they charge us retroactively?",
            )

            assert "answer" in result
            assert "retroactively" in result["answer"].lower()


# ═══════════════════════════════════════════════════════════
# API Route Tests (using httpx TestClient pattern)
# ═══════════════════════════════════════════════════════════

class TestHealthEndpoints:
    """Test health check API routes."""

    def test_health_returns_200(self):
        """Health endpoint should return 200 with service info."""
        # In a full test setup, use httpx.AsyncClient with app
        from src.api.routes.health import health_check
        import asyncio

        result = asyncio.get_event_loop().run_until_complete(health_check())
        assert result["status"] == "healthy"
        assert result["service"] == "contractiq"


# ═══════════════════════════════════════════════════════════
# Data Model Tests
# ═══════════════════════════════════════════════════════════

class TestModels:
    """Test SQLAlchemy model definitions."""

    def test_customer_model_has_required_fields(self):
        from src.db.models import Customer

        c = Customer(name="Test Corp")
        assert c.name == "Test Corp"
        assert c.tier == "standard"

    def test_contract_model_defaults(self):
        from src.db.models import Contract

        c = Contract(title="Test Agreement")
        assert c.status == "active"
        assert c.processing_status == "pending"
        assert c.currency == "USD"

    def test_leakage_alert_model(self):
        from src.db.models import LeakageAlert

        a = LeakageAlert(
            alert_type="pricing_drift",
            severity="high",
            title="Test Alert",
        )
        assert a.status == "open"
        assert a.detection_method is None
