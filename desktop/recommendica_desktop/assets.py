"""Figures stored once, by content hash.

The editor uploads a figure to ``POST /api/v1/assets/`` and keeps the
returned ``/api/v1/assets/<hash>.<ext>`` URL in the paper, exactly as it does
on the website. The desktop serves that API from this store, so papers stay
small and the same image is written to disk only once.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import tempfile
from pathlib import Path

URL_PREFIX = "/api/v1/assets/"
MAX_ASSET_BYTES = 16_000_000

_NAME = re.compile(r"^[0-9a-f]{40}\.(png|jpg|gif|webp|svg)$")
TYPES = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "svg": "image/svg+xml"}
EXTENSIONS = {value: key for key, value in TYPES.items()}


class AssetError(ValueError):
    """An upload that is not an image this app stores."""


def sniff_image(data: bytes) -> str | None:
    """The image type from the bytes themselves; the file name may lie."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    head = data[:1024].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        return "svg"
    return None


def decode_data_url(value: str) -> tuple[str, bytes] | None:
    """``(media type, bytes)`` of a ``data:`` URL, or None."""
    match = re.match(r"^data:([^;,]*)(;base64)?,(.*)$", value, re.DOTALL)
    if not match:
        return None
    media_type = match.group(1) or "text/plain"
    payload = match.group(3)
    try:
        if match.group(2):
            return media_type, base64.b64decode(payload, validate=False)
        from urllib.parse import unquote_to_bytes

        return media_type, unquote_to_bytes(payload)
    except ValueError:
        return None


def data_url(media_type: str, data: bytes) -> str:
    return f"data:{media_type};base64,{base64.b64encode(data).decode('ascii')}"


class AssetStore:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def put(self, data: bytes) -> str:
        """Stores image bytes and returns their ``/api/v1/assets/...`` URL."""
        if len(data) > MAX_ASSET_BYTES:
            raise AssetError("Images must be smaller than 15 MB.")
        kind = sniff_image(data)
        if kind is None:
            raise AssetError("Only PNG, JPEG, GIF, WebP and SVG images can be stored.")
        name = f"{hashlib.sha256(data).hexdigest()[:40]}.{kind}"
        target = self.folder / name
        if not target.exists():
            handle, temporary = tempfile.mkstemp(dir=self.folder, prefix=".upload-")
            try:
                with os.fdopen(handle, "wb") as stream:
                    stream.write(data)
                os.replace(temporary, target)
            except BaseException:
                Path(temporary).unlink(missing_ok=True)
                raise
        return URL_PREFIX + name

    def path_for(self, url: str) -> Path | None:
        """The file behind an asset URL, or None for anything else."""
        if not isinstance(url, str) or not url.startswith(URL_PREFIX):
            return None
        name = url[len(URL_PREFIX):]
        if not _NAME.match(name):
            return None
        path = self.folder / name
        return path if path.is_file() else None

    def read(self, url: str) -> tuple[str, bytes] | None:
        """``(media type, bytes)`` for an asset URL or an inline data URL."""
        if url.startswith("data:"):
            return decode_data_url(url)
        path = self.path_for(url)
        if path is None:
            return None
        return TYPES[path.suffix.lstrip(".")], path.read_bytes()
