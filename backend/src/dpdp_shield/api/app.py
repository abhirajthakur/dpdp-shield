"""FastAPI application factory."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from dpdp_shield.api.audit_recorder import record_rejected_request
from dpdp_shield.api.routes.api_keys import router as api_keys_router
from dpdp_shield.api.routes.audit import router as audit_router
from dpdp_shield.api.routes.auth import router as auth_router
from dpdp_shield.api.routes.chat import router as chat_router
from dpdp_shield.api.routes.chat_completions import router as chat_completions_router
from dpdp_shield.api.routes.erasure import router as erasure_router
from dpdp_shield.api.routes.health import router as health_router
from dpdp_shield.core.config import get_settings
from dpdp_shield.core.logging import configure_logging, log_event, request_id_var
from dpdp_shield.registry import build_auth_rate_limiter


def _safe_request_path(request: Request) -> str:
    """Return the request path with path parameters replaced, never query."""
    if request.scope.get("route") is None:
        return "<unmatched>"
    path = request.url.path
    for name, value in request.scope.get("path_params", {}).items():
        if value is not None:
            path = path.replace(f"/{value}", f"/{{{name}}}")
    return path


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title="dpdp-shield")
    app.state.auth_rate_limiter = build_auth_rate_limiter(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_logging(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = str(uuid.uuid4())
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500
        error_type: str | None = None
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        except Exception as exc:
            error_type = type(exc).__name__
            raise
        finally:
            fields: dict[str, object] = {
                "method": request.method,
                "path": _safe_request_path(request),
                "statusCode": status_code,
                "durationMs": round((time.perf_counter() - started) * 1000, 3),
            }
            if error_type is not None:
                fields["errorType"] = error_type
            log_event(
                "request_failed" if error_type is not None else "request_completed",
                level=logging.ERROR if error_type is not None else logging.INFO,
                **fields,
            )
            request_id_var.reset(token)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        record_rejected_request(request)
        return JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "error": {
                        "code": "invalid_request",
                        "message": "Invalid request",
                    },
                    "sentToModel": False,
                }
            },
        )

    app.include_router(health_router)
    app.include_router(chat_completions_router)
    app.include_router(chat_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(erasure_router, prefix="/api")
    app.include_router(api_keys_router, prefix="/api")
    app.include_router(auth_router)

    return app


app = create_app()


def main():
    import uvicorn

    uvicorn.run("dpdp_shield.api.app:app", reload=True)


if __name__ == "__main__":
    main()
