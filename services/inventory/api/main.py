"""Fabrica de aplicacion FastAPI y manejo centralizado de errores de dominio."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from services.inventory.api.middleware import CorrelationIdMiddleware
from services.inventory.api.routes import router
from services.inventory.application.ports import InventoryRepository
from services.inventory.domain.exceptions import (
    InventoryDomainError,
    VehicleAlreadyDecommissionedError,
    VehicleAlreadyExistsError,
    VehicleNotFoundError,
)
from services.inventory.infrastructure.config import (
    InventorySettings,
    get_inventory_settings,
)
from services.inventory.infrastructure.dynamodb_repository import (
    DynamoDBInventoryRepository,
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
    @app.exception_handler(VehicleNotFoundError)
    async def _not_found_handler(_request: Request, exc: VehicleNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(VehicleAlreadyExistsError)
    async def _already_exists_handler(
        _request: Request,
        exc: VehicleAlreadyExistsError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(VehicleAlreadyDecommissionedError)
    async def _decommissioned_handler(
        _request: Request,
        exc: VehicleAlreadyDecommissionedError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(InventoryDomainError)
    async def _domain_error_handler(
        _request: Request,
        exc: InventoryDomainError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": str(exc)},
        )


def create_app(
    *,
    settings: InventorySettings | None = None,
    repository: InventoryRepository | None = None,
    event_publisher: EventPublisher | None = None,
) -> FastAPI:
    """Construye la aplicacion FastAPI con inyeccion de adaptadores reales o de prueba."""
    resolved_settings = settings or get_inventory_settings()
    logger = get_logger(
        name="urbanmove.inventory",
        service_name=resolved_settings.service_name,
        level=resolved_settings.log_level,
    )

    aws_factory = AWSClientFactory(resolved_settings)

    if repository is None:
        dynamodb = aws_factory.create_resource("dynamodb")
        repository = DynamoDBInventoryRepository(
            table=dynamodb.Table(resolved_settings.inventory_table_name),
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
        title="UrbanMove Inventory Service",
        version="0.1.0",
        description=(
            "Microservicio de inventario de recursos (activos bicicleta y patinete de UrbanMove)."
        ),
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
