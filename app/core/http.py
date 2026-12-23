import json
import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.services.profiles import ProfileNotFoundError

logger = logging.getLogger("evabot")


def error_response(
    request: Request,
    status: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {"code": code, "message": message},
            "request_id": request.state.request_id,
        },
        headers=headers,
    )


async def request_logging(request: Request, call_next: RequestResponseEndpoint) -> Response:
    request.state.request_id = str(uuid4())
    started = perf_counter()
    status = 500
    try:
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error(
                "unexpected_error request_id=%s exception_type=%s",
                request.state.request_id,
                type(exc).__name__,
            )
            response = error_response(
                request, 500, "internal_error", "An unexpected error occurred"
            )
        status = response.status_code
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-API-Version"] = "1"
        return response
    finally:
        route = request.scope.get("route")
        logger.info(
            json.dumps(
                {
                    "event": "request",
                    "request_id": request.state.request_id,
                    "route": getattr(route, "path", "unmatched"),
                    "method": request.method,
                    "status": status,
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                }
            )
        )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        codes = {401: "unauthorized", 403: "forbidden", 404: "not_found"}
        return error_response(
            request,
            exc.status_code,
            codes.get(exc.status_code, "http_error"),
            str(exc.detail),
            exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _exc: RequestValidationError) -> JSONResponse:
        return error_response(
            request, 422, "validation_error", "Unexpected or invalid request parameters"
        )

    @app.exception_handler(ProfileNotFoundError)
    async def profile_not_found(request: Request, _exc: ProfileNotFoundError) -> JSONResponse:
        return error_response(request, 404, "profile_not_found", "Employee profile not found")

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error(
            "database_error request_id=%s exception_type=%s",
            request.state.request_id,
            type(exc).__name__,
        )
        return error_response(
            request, 503, "database_unavailable", "Database is temporarily unavailable"
        )
