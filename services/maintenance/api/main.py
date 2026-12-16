"""Fabrica de aplicacion FastAPI y manejo centralizado de errores de dominio."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from services.maintenance.api.middleware import CorrelationIdMiddleware
from services.maintenance.api.routes import router
from services.maintenance.application.ports import MaintenanceRepository
from services.maintenance.domain.exceptions import (
    ActiveOrderAlreadyExistsError,
    InvalidOrderTransitionError,
    MaintenanceDomainError,
    OrderNotFoundError,
)
from services.maintenance.infrastructure.config import (
    MaintenanceSettings,
    get_maintenance_settings,
)
from services.maintenance.infrastructure.dynamodb_repository import (
    DynamoDBMaintenanceRepository,
)
from shared.aws import AWSClientFactory
from shared.events import (
    EventFactory,
    EventPublisher,
    InMemoryEventPublisher,
    SNSEventPublisher,
)
from shared.logging import get_logger


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(OrderNotFoundError)
    async def _not_found_handler(_request: Request, exc: OrderNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(ActiveOrderAlreadyExistsError)
    async def _active_exists_handler(
        _request: Request,
        exc: ActiveOrderAlreadyExistsError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(InvalidOrderTransitionError)
    async def _invalid_transition_handler(
        _request: Request,
        exc: InvalidOrderTransitionError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": str(exc),
                "current_status": exc.current_status.value,
                "target_status": exc.target_status.value,
            },
        )

    @app.exception_handler(MaintenanceDomainError)
    async def _domain_error_handler(
        _request: Request,
        exc: MaintenanceDomainError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": str(exc)},
        )


def create_app(
    *,
    settings: MaintenanceSettings | None = None,
    repository: MaintenanceRepository | None = None,
    event_publisher: EventPublisher | None = None,
) -> FastAPI:
    """Construye la aplicacion FastAPI con inyeccion de adaptadores reales o de prueba."""
    resolved_settings = settings or get_maintenance_settings()
    logger = get_logger(
        name="urbanmove.maintenance",
        service_name=resolved_settings.service_name,
        level=resolved_settings.log_level,
    )

    aws_factory = AWSClientFactory(resolved_settings)

    if repository is None:
        dynamodb = aws_factory.create_resource("dynamodb")
        repository = DynamoDBMaintenanceRepository(
            table=dynamodb.Table(resolved_settings.maintenance_table_name),
        )

    if event_publisher is None:
        if resolved_settings.events_topic_arn:
            sns_client = aws_factory.create_client("sns")
            event_publisher = SNSEventPublisher(
                sns_client=sns_client,
                topic_arn=resolved_settings.events_topic_arn,
            )
        else:
            logger.warning("URBANMOVE_EVENTS_TOPIC_ARN not set; using InMemoryEventPublisher")
            event_publisher = InMemoryEventPublisher()

    application = FastAPI(
        title="UrbanMove Maintenance Service",
        version="0.1.0",
        description="Microservicio de ordenes de mantenimiento de vehiculos de UrbanMove.",
    )

    application.state.settings = resolved_settings
    application.state.repository = repository
    application.state.event_publisher = event_publisher
    application.state.event_factory = EventFactory(source=resolved_settings.service_name)

    application.add_middleware(CorrelationIdMiddleware)
    _register_exception_handlers(application)
    application.include_router(router)
    return application


app = create_app()
