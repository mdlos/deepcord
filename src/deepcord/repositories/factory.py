from __future__ import annotations

from typing import Any

from deepcord.config import DeepCordConfig
from deepcord.repositories.base import DeepCordRepository
from deepcord.repositories.json_store import JSONRepository
from deepcord.repositories.mysql import MySQLRepository


def create_repository(
    config: DeepCordConfig,
    *,
    mysql_db: Any | None = None,
) -> DeepCordRepository:
    """Instantiate the configured repository backend."""
    backend = config.storage_backend.strip().lower()
    if backend == "json":
        return JSONRepository(config.json_data_file)
    if backend == "mysql":
        return MySQLRepository(config=config, db=mysql_db)
    raise ValueError(f"Unsupported storage backend: {config.storage_backend}")
