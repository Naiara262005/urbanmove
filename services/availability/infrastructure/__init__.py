"""Capa de infraestructura del microservicio availability."""

from services.availability.infrastructure.config import (
    AvailabilitySettings,
    get_availability_settings,
)
from services.availability.infrastructure.dynamodb_repository import (
    ZONE_STATUS_INDEX_NAME,
    DynamoDBAvailabilityRepository,
)
from services.availability.infrastructure.in_memory_repository import (
    InMemoryAvailabilityRepository,
)

__all__ = [
    "ZONE_STATUS_INDEX_NAME",
    "AvailabilitySettings",
    "DynamoDBAvailabilityRepository",
    "InMemoryAvailabilityRepository",
    "get_availability_settings",
]
