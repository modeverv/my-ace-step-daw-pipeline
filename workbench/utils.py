from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote


_AUDIO_MIME = {
    ".wav": "audio/wav",
    ".wave": "audio/wav",
    ".flac": "audio/flac",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".aif": "audio/aiff",
    ".aiff": "audio/aiff",
}


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex


def slugify(value: str, *, fallback: str = "project", max_length: int = 64) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip().lower()
    normalized = re.sub(r"[\s/\\:]+", "-", normalized)
    normalized = re.sub(r"[^\w.-]+", "", normalized, flags=re.UNICODE)
    normalized = re.sub(r"[-_.]{2,}", "-", normalized).strip("-_.")
    return (normalized or fallback)[:max_length].rstrip("-_.") or fallback


def ensure_within(
    candidate: str | Path,
    roots: Path | Iterable[Path],
    *,
    must_exist: bool = False,
) -> Path:
    """Resolve *candidate* and reject paths outside every allowed root.

    ``Path.resolve(strict=False)`` resolves existing symlinks and normalizes ``..``.
    This makes the same validation suitable for existing inputs and future output
    paths whose final component does not yet exist.
    """

    path = Path(candidate).expanduser().resolve(strict=must_exist)
    root_list = [roots] if isinstance(roots, Path) else list(roots)
    for root in root_list:
        resolved_root = Path(root).expanduser().resolve(strict=False)
        try:
            path.relative_to(resolved_root)
            return path
        except ValueError:
            continue
    allowed = ", ".join(str(Path(root).resolve(strict=False)) for root in root_list)
    raise ValueError(f"path is outside allowed roots: {path} (allowed: {allowed})")


def relative_media_url(path: Path, data_root: Path, output_root: Path) -> str:
    resolved = ensure_within(path, [data_root, output_root], must_exist=True)
    for namespace, root in (("data", data_root), ("output", output_root)):
        try:
            relative = resolved.relative_to(root.resolve())
            encoded = "/".join(quote(part, safe="") for part in relative.parts)
            return f"/media/{namespace}/{encoded}"
        except ValueError:
            continue
    raise ValueError(f"cannot create media URL for {resolved}")


def audio_mime(path: Path) -> str:
    return _AUDIO_MIME.get(path.suffix.lower(), "application/octet-stream")


def dump_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)


def load_json(value: str | None, default: Any = None) -> Any:
    if not value:
        return default
    return json.loads(value)


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def safe_filename_suffix(filename: str | None) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in _AUDIO_MIME:
        raise ValueError(f"unsupported audio extension: {suffix or '(none)'}")
    return suffix
