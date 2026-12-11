"""Configuracion especifica del microservicio inventory."""

from functools import lru_cache

from shared.config import Settings


class InventorySettings(Settings):
    """Ajustes de inventory cargados desde variables de entorno."""

    urbanmove_service_name: str = "inventory"
    inventory_table_name: str = "urbanmove-inventory-dev"


@lru_cache(maxsize=1)
def get_inventory_settings() -> InventorySettings:
    """Devuelve una instancia cacheada de InventorySettings."""
    return InventorySettings()
