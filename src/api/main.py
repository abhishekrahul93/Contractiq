"""ContractIQ — FastAPI Application Entry Point."""

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.common.config import get_settings
from src.common.logging import setup_logging, get_logger
from src.api.routes import contracts, alerts, analytics, explainer, health

settings = get_settings()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application startup and shutdown."""
    setup_logging()
    logger.info("ContractIQ starting", version=settings.app_version, env=settings.environment)
    yield
    logger.info("ContractIQ shutting down")


app = FastAPI(
    title="ContractIQ API",
    description="AI-Powered Contract Intelligence & Revenue Leakage Detection Platform",
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.environment == "development" else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register route modules
app.include_router(health.router, tags=["Health"])
app.include_router(contracts.router, prefix="/api/v1/contracts", tags=["Contracts"])
app.include_router(alerts.router, prefix="/api/v1/alerts", tags=["Leakage Alerts"])
app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["Analytics"])
app.include_router(explainer.router, prefix="/api/v1/explain", tags=["AI Explainer"])
