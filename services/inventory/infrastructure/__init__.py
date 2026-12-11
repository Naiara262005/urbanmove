"""Capa de infraestructura del microservicio inventory."""

from services.inventory.infrastructure.config import (
    InventorySettings,
    get_inventory_settings,
)
from services.inventory.infrastructure.dynamodb_repository import (
    ZONE_STATUS_INDEX_NAME,
    DynamoDBInventoryRepository,
)
from services.inventory.infrastructure.in_memory_repository import (
    InMemoryInventoryRepository,
)

__all__ = [
    "ZONE_STATUS_INDEX_NAME",
    "DynamoDBInventoryRepository",
    "InMemoryInventoryRepository",
    "InventorySettings",
    "get_inventory_settings",
]
