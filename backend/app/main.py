from contextlib import asynccontextmanager

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.api import applications, audit, auth, health, insights, transactions, users
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.metrics import MetricsMiddleware, metrics_response
from app.security.headers import SecurityHeadersMiddleware


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="BCom Digital KYC API",
        description="BCom Bank PLC: Banking on Trust. Secured by Technology. "
        "DEMO / NON-PRODUCTION: synthetic data only.",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if s.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if s.docs_enabled else None,
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(MetricsMiddleware)
    if s.cors_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=s.cors_list,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return metrics_response()

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        logging.getLogger("app").error(
            "Unhandled error on %s %s", request.method, request.url.path, exc_info=exc
        )
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    for r in (
        health.router,
        auth.router,
        users.router,
        audit.router,
        applications.router,
        insights.router,
        transactions.router,
    ):
        app.include_router(r)
    return app


app = create_app()
