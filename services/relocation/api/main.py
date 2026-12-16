"""Fabrica de aplicacion FastAPI y manejo centralizado de errores de dominio."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from services.relocation.api.middleware import CorrelationIdMiddleware
from services.relocation.api.routes import router
from services.relocation.application.ports import RelocationRepository
from services.relocation.domain.exceptions import (
    DuplicateOrderError,
    InvalidOrderTransitionError,
    OrderNotFoundError,
    RelocationDomainError,
)
from services.relocation.infrastructure.config import (
    RelocationSettings,
    get_relocation_settings,
)
from services.relocation.infrastructure.dynamodb_repository import (
    DynamoDBRelocationRepository,
)
from shared.aws import AWSClientFactory
from shared.events import (
    EventFactory,
    EventPublisher,
    InMemoryEventPublisher,
    SNSEventPublisher,
)
from shared.idempotency import DynamoDBProcessedEventsStore, ProcessedEventsStore
from shared.logging import get_logger


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(OrderNotFoundError)
    async def _not_found_handler(_request: Request, exc: OrderNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(DuplicateOrderError)
    async def _duplicate_handler(_request: Request, exc: DuplicateOrderError) -> JSONResponse:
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

    @app.exception_handler(RelocationDomainError)
    async def _domain_error_handler(
        _request: Request,
        exc: RelocationDomainError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": str(exc)},
        )


def create_app(
    *,
    settings: RelocationSettings | None = None,
    repository: RelocationRepository | None = None,
    event_publisher: EventPublisher | None = None,
    processed_events_store: ProcessedEventsStore | None = None,
) -> FastAPI:
    """Construye la aplicacion FastAPI con inyeccion de adaptadores reales o de prueba."""
    resolved_settings = settings or get_relocation_settings()
    logger = get_logger(
        name="urbanmove.relocation",
        service_name=resolved_settings.service_name,
        level=resolved_settings.log_level,
    )

    aws_factory = AWSClientFactory(resolved_settings)

    if repository is None:
        dynamodb = aws_factory.create_resource("dynamodb")
        repository = DynamoDBRelocationRepository(
            table=dynamodb.Table(resolved_settings.relocation_table_name),
        )

    if processed_events_store is None:
        dynamodb = aws_factory.create_resource("dynamodb")
        processed_events_store = DynamoDBProcessedEventsStore(
            table=dynamodb.Table(resolved_settings.processed_events_table_name),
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
        title="UrbanMove Relocation Service",
        version="0.1.0",
        description="Microservicio de ordenes de recolocacion entre zonas de UrbanMove.",
    )

    application.state.settings = resolved_settings
    application.state.repository = repository
    application.state.event_publisher = event_publisher
    application.state.event_factory = EventFactory(source=resolved_settings.service_name)
    application.state.processed_events_store = processed_events_store

    application.add_middleware(CorrelationIdMiddleware)
    _register_exception_handlers(application)
    application.include_router(router)
    return application


app = create_app()
