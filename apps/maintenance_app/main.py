"""Fabrica de aplicacion FastAPI para la App de Mantenimiento y Operaciones."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from apps.maintenance_app.clients import (
    BackendGateway,
    HttpBackendGateway,
    UpstreamServiceError,
)
from apps.maintenance_app.config import (
    MaintenanceAppSettings,
    get_maintenance_app_settings,
)
from apps.maintenance_app.middleware import CorrelationIdMiddleware
from apps.maintenance_app.routes import router
from shared.logging import get_correlation_id


def create_app(
    *,
    settings: MaintenanceAppSettings | None = None,
    gateway: BackendGateway | None = None,
) -> FastAPI:
    """Construye la App de Mantenimiento con gateway HTTP real o inyectado."""
    resolved_settings = settings or get_maintenance_app_settings()
    resolved_gateway = gateway or HttpBackendGateway(resolved_settings)

    application = FastAPI(
        title="UrbanMove Maintenance & Operations App",
        version="0.1.0",
        description=(
            "Interfaz operativa para personal de mantenimiento y operaciones de UrbanMove."
        ),
    )

    application.state.settings = resolved_settings
    application.state.gateway = resolved_gateway

    @application.exception_handler(UpstreamServiceError)
    async def _upstream_error_handler(
        _request: Request,
        exc: UpstreamServiceError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "service": exc.service,
                "correlation_id": get_correlation_id(),
            },
        )

    application.add_middleware(CorrelationIdMiddleware)
    application.include_router(router)
    return application


app = create_app()
