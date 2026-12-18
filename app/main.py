"""Composition root: the only place that knows every module (architecture.md §5.1)."""

from fastapi import APIRouter, FastAPI
from sqlalchemy import text

from services.booking.api import BookingUsageReader
from services.booking.routes import router as booking_router
from services.catalog.routes import router as catalog_router
from services.identity.routes import router as identity_router
from services.platform.config import get_settings
from services.platform.db import session_factory
from services.platform.errors import install_error_handlers
from services.platform.logging import configure_logging
from services.platform.observability import ObservabilityMiddleware, metrics_endpoint
from services.policy.api import set_usage_reader
from services.policy.routes import router as policy_router

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    # ADR-001 rule 3: booking implements policy's UsageReader port
    set_usage_reader(BookingUsageReader())

    app = FastAPI(
        title="UniReserve API",
        version="0.2.0",
        summary="University GPU reservation (modular monolith, Mission 02)",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
    )
    app.add_middleware(ObservabilityMiddleware)
    install_error_handlers(app)

    ops = APIRouter(tags=["ops"])

    @ops.get("/health", operation_id="getHealth")
    def health() -> dict[str, str]:
        try:
            with session_factory()() as session:
                session.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001 - report, don't crash the probe
            return {"status": "degraded"}
        return {"status": "ok"}

    for router in (ops, identity_router, catalog_router, policy_router, booking_router):
        app.include_router(router, prefix=API_PREFIX)
    app.add_api_route("/metrics", metrics_endpoint, include_in_schema=False)
    return app


app = create_app()
