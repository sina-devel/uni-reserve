"""Correlation IDs, request logging and Prometheus RED metrics (QAS-9, NFR-OBS-1)."""

import logging
import time
import uuid

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from services.platform.logging import correlation_id

log = logging.getLogger("unireserve.http")

HEADER = "X-Correlation-ID"

REQUESTS = Counter("unireserve_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram(
    "unireserve_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        cid = request.headers.get(HEADER) or str(uuid.uuid4())
        token = correlation_id.set(cid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            correlation_id.reset(token)
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
        REQUESTS.labels(request.method, route_path, str(response.status_code)).inc()
        LATENCY.labels(request.method, route_path).observe(elapsed)
        response.headers[HEADER] = cid
        if route_path != "/metrics":
            log.info(
                "request",
                extra={
                    "fields": {
                        "correlationId": cid,
                        "method": request.method,
                        "route": route_path,
                        "status": response.status_code,
                        "durationMs": round(elapsed * 1000, 1),
                    }
                },
            )
        return response


def metrics_endpoint() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
