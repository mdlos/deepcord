from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path

_DEFAULT_BASE_DIR = Path(__file__).resolve().parents[2] / "server"


def _default_public_dir() -> Path:
    return _DEFAULT_BASE_DIR / "public"


def _default_uploads_dir() -> Path:
    return _DEFAULT_BASE_DIR / "uploads"


def _default_knowledge_dir() -> Path:
    return _DEFAULT_BASE_DIR / "conhecimento"


def _default_json_data_file() -> Path:
    return _DEFAULT_BASE_DIR / "user_data.json"


@dataclass
class DeepCordConfig:
    """Centralized runtime configuration for DeepCord."""

    storage_backend: str = "json"
    host: str = "0.0.0.0"
    port: int = 8081
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = "usuario"
    db_password: str = "senha"
    db_name: str = "chat_system"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "phi3"
    orchestrator_model: str = "refinedneuro/refinedtoolcallv5-3b"
    public_dir: Path = field(default_factory=_default_public_dir)
    uploads_dir: Path = field(default_factory=_default_uploads_dir)
    knowledge_dir: Path = field(default_factory=_default_knowledge_dir)
    json_data_file: Path = field(default_factory=_default_json_data_file)

    @classmethod
    def from_env(cls, base_dir: Path | None = None) -> "DeepCordConfig":
        resolved_base = Path(base_dir) if base_dir is not None else _DEFAULT_BASE_DIR

        storage_raw = os.environ.get("DEEPCORD_STORAGE", "json").strip().lower()
        storage_backend = storage_raw or "json"

        public_override = os.environ.get("DEEPCORD_PUBLIC_DIR", "").strip()
        uploads_override = os.environ.get("DEEPCORD_UPLOADS_DIR", "").strip()
        knowledge_override = os.environ.get("DEEPCORD_KNOWLEDGE_DIR", "").strip()
        json_override = os.environ.get("DEEPCORD_JSON_FILE", "").strip()

        return cls(
            storage_backend=storage_backend,
            host=os.environ.get("DEEPCORD_HOST", "0.0.0.0"),
            port=int(os.environ.get("DEEPCORD_PORT", "8081")),
            db_host=os.environ.get("DEEPCORD_DB_HOST", "127.0.0.1"),
            db_port=int(os.environ.get("DEEPCORD_DB_PORT", "3306")),
            db_user=os.environ.get("DEEPCORD_DB_USER", "usuario"),
            db_password=os.environ.get("DEEPCORD_DB_PASSWORD", "senha"),
            db_name=os.environ.get("DEEPCORD_DB_NAME", "chat_system"),
            ollama_host=os.environ.get("DEEPCORD_OLLAMA_HOST", "http://localhost:11434"),
            ollama_model=os.environ.get("DEEPCORD_OLLAMA_MODEL", "phi3"),
            orchestrator_model=os.environ.get(
                "DEEPCORD_ORCHESTRATOR_MODEL", "refinedneuro/refinedtoolcallv5-3b"
            ),
            public_dir=Path(public_override) if public_override else resolved_base / "public",
            uploads_dir=Path(uploads_override) if uploads_override else resolved_base / "uploads",
            knowledge_dir=(
                Path(knowledge_override) if knowledge_override else resolved_base / "conhecimento"
            ),
            json_data_file=(
                Path(json_override) if json_override else resolved_base / "user_data.json"
            ),
        )
