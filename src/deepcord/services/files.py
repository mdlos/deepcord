from __future__ import annotations

import base64
from pathlib import Path
import uuid

ALLOWED_UPLOAD_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".pdf",
        ".txt",
        ".md",
        ".csv",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".zip",
        ".mp3",
        ".wav",
        ".m4a",
        ".ogg",
        ".mp4",
        ".webm",
        ".mov",
    }
)

MAX_WS_UPLOAD_BYTES = 25 * 1024 * 1024

_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp"})
_VIDEO_EXTENSIONS = frozenset({".mp4", ".webm", ".mov"})
_AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".m4a", ".ogg"})


def safe_resolve_under(base_dir: Path, rel_path: str) -> Path | None:
    """Resolve a relative path safely under ``base_dir``, blocking traversal."""
    if not rel_path or "\x00" in rel_path or "\\" in rel_path or rel_path.startswith("/"):
        return None
    rel = Path(rel_path)
    if rel.is_absolute() or rel.drive or ".." in rel.parts:
        return None
    base = base_dir.resolve()
    target = (base / rel).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        return None
    return target


def _classify_message_type(ext: str) -> str:
    if ext in _IMAGE_EXTENSIONS:
        return "image"
    if ext in _VIDEO_EXTENSIONS:
        return "video"
    if ext in _AUDIO_EXTENSIONS:
        return "audio"
    return "file"


def save_base64_upload(
    uploads_dir: Path,
    filename: str,
    file_data: str,
) -> tuple[str, str, int, str]:
    """Validate and persist a Base64-encoded upload inside ``uploads_dir``.

    Returns ``(unique_name, safe_display, size, message_type)``.
    """
    if not filename or not file_data:
        raise ValueError("Nome e dados do arquivo são obrigatórios")

    safe_display = Path(filename.replace("\\", "/")).name
    ext = Path(safe_display).suffix.lower()
    if not safe_display or safe_display in {".", ".."} or ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError("Tipo de arquivo não permitido")

    payload = file_data
    if payload.startswith("data:"):
        if "," not in payload:
            raise ValueError("Dados de arquivo inválidos")
        payload = payload.split(",", 1)[1]

    payload = "".join(payload.split())
    if not payload:
        raise ValueError("Dados de arquivo inválidos")

    try:
        raw_bytes = base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise ValueError("Dados de arquivo inválidos") from exc

    if len(raw_bytes) > MAX_WS_UPLOAD_BYTES:
        raise ValueError("Arquivo excede o limite permitido (25MB)")

    uploads_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}{ext}"
    (uploads_dir / unique_name).write_bytes(raw_bytes)

    return (unique_name, safe_display, len(raw_bytes), _classify_message_type(ext))
