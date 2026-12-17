"""RFC 9457 problem details with machine-readable codes (business-rules.md §3)."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from services.platform.logging import correlation_id

log = logging.getLogger(__name__)

PROBLEM_JSON = "application/problem+json"


class DomainError(Exception):
    """A rule or invariant violation that maps to one problem response."""

    def __init__(
        self,
        code: str,
        status: int,
        detail: str | None = None,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(f"{code}: {detail or ''}")
        self.code = code
        self.status = status
        self.detail = detail
        self.details = details
        self.headers = headers


def not_found(what: str = "Resource") -> DomainError:
    return DomainError("NOT_FOUND", 404, f"{what} not found")


def forbidden(detail: str = "Not allowed") -> DomainError:
    return DomainError("FORBIDDEN", 403, detail)


def problem_response(
    request: Request,
    status: int,
    code: str,
    detail: str | None = None,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://unireserve.example/problems/{code.lower().replace('_', '-')}",
        "title": code.replace("_", " ").capitalize(),
        "status": status,
        "code": code,
        "instance": request.url.path,
        "correlationId": correlation_id.get(),
    }
    if detail:
        body["detail"] = detail
    if details:
        body["details"] = jsonable_encoder(details)
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=headers)


_HTTP_CODES = {401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND"}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain(request: Request, exc: DomainError) -> JSONResponse:
        return problem_response(request, exc.status, exc.code, exc.detail, exc.details, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return problem_response(
            request, 422, "VALIDATION_ERROR", "Request is invalid", {"errors": errors}
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "VALIDATION_ERROR")
        return problem_response(request, exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return problem_response(request, 500, "INTERNAL_ERROR", "Unexpected error")
