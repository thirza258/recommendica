"""The loopback HTTP server behind the editor page.

Chromium only runs the editor's module workers (the LaTeX renderer) from a
real origin, not from ``file://``, so the shell serves the built page on
``127.0.0.1``. The port is fixed by default so the origin, and with it the
page's local storage (theme, course progress), stays the same between runs.

Besides the static page the server answers:

* ``/qwebchannel.js`` — Qt WebChannel's client, read from Qt's resources;
* ``/api/v1/assets/`` — figure uploads and downloads (see :mod:`assets`);
* ``/api/v1/assistant/`` — a clear "not available" answer;
* ``/desktop/staged/<token>/<n>`` — files picked in a native Import dialog,
  readable once per import.

Only loopback connections with a matching ``Host`` header are served, which
stops DNS-rebinding pages from reaching it, and uploads are refused when the
``Origin`` header names another site.
"""

from __future__ import annotations

import email.policy
import json
import logging
import mimetypes
import secrets
import threading
import time
from dataclasses import dataclass, field
from email.parser import BytesParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .assets import URL_PREFIX, AssetError, AssetStore, TYPES

log = logging.getLogger(__name__)

DEFAULT_PORT = 47319
PORT_ATTEMPTS = 20
MAX_UPLOAD = 16_500_000
STAGE_SECONDS = 600

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/woff", ".woff")
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("application/wasm", ".wasm")


@dataclass
class StagedImport:
    files: list[tuple[str, Path, str]]
    created: float = field(default_factory=time.monotonic)


class StagedFiles:
    """Files the user picked in a native dialog, served to the page once."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._imports: dict[str, StagedImport] = {}

    def stage(self, files: list[tuple[str, Path, str]]) -> str:
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._expire()
            self._imports[token] = StagedImport(files)
        return token

    def get(self, token: str, index: int) -> tuple[Path, str] | None:
        with self._lock:
            self._expire()
            staged = self._imports.get(token)
            if staged is None or not 0 <= index < len(staged.files):
                return None
            _, path, media_type = staged.files[index]
            return path, media_type

    def release(self, token: str) -> None:
        with self._lock:
            self._imports.pop(token, None)

    def _expire(self) -> None:
        now = time.monotonic()
        for token in [token for token, staged in self._imports.items() if now - staged.created > STAGE_SECONDS]:
            del self._imports[token]


class DesktopServer:
    def __init__(
        self,
        web_root: Path,
        assets: AssetStore,
        channel_script: bytes,
        *,
        preferred_port: int = DEFAULT_PORT,
    ) -> None:
        self.web_root = web_root.resolve()
        self.assets = assets
        self.channel_script = channel_script
        self.staged = StagedFiles()
        self.preferred_port = preferred_port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        if self._server is None:
            raise RuntimeError("The server is not running.")
        return self._server.server_address[1]

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        handler = _handler_for(self)
        last_error: OSError | None = None
        ports = [self.preferred_port + offset for offset in range(PORT_ATTEMPTS)] if self.preferred_port else [0]
        for port in ports:
            try:
                self._server = ThreadingHTTPServer(("127.0.0.1", port), handler)
                break
            except OSError as error:
                last_error = error
        else:
            raise RuntimeError(f"No free local port for the editor page: {last_error}")
        self._server.daemon_threads = True
        running = self._server
        self._thread = threading.Thread(target=lambda: running.serve_forever(poll_interval=0.1), name="recommendica-server", daemon=True)
        self._thread.start()
        log.info("Serving the editor at %s", self.origin)

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def _parse_upload(content_type: str, body: bytes) -> bytes:
    """The bytes of the ``file`` field of a multipart/form-data body."""
    if not content_type.lower().startswith("multipart/form-data"):
        raise AssetError("Send the image as a form upload.")
    message = BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
    )
    for part in message.iter_parts():
        if part.get_param("name", header="content-disposition") == "file":
            payload = part.get_payload(decode=True)
            if isinstance(payload, bytes):
                return payload
    raise AssetError("The upload has no file.")


def _handler_for(server: DesktopServer) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "RecommendicaDesktop"
        sys_version = ""

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - signature from the base class
            log.debug("%s - %s", self.address_string(), format % args)

        # ── Guards ───────────────────────────────────────────────────────
        def _allowed_host(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            return host in {f"127.0.0.1:{server.port}", f"localhost:{server.port}"}

        def _same_origin(self) -> bool:
            origin = self.headers.get("Origin")
            return origin is None or origin in {server.origin, f"http://localhost:{server.port}"}

        # ── Responses ────────────────────────────────────────────────────
        def _send(self, status: int, body: bytes, content_type: str, *, cache: str = "no-cache", extra: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            for name, value in (extra or {}).items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, value: object) -> None:
            self._send(status, json.dumps(value).encode("utf-8"), "application/json; charset=utf-8")

        def _not_found(self) -> None:
            self._send(HTTPStatus.NOT_FOUND, b"Not found", "text/plain; charset=utf-8")

        # ── Routes ───────────────────────────────────────────────────────
        def do_HEAD(self) -> None:  # noqa: N802 - http.server naming
            self.do_GET()

        def do_GET(self) -> None:  # noqa: N802
            if not self._allowed_host():
                self._send(HTTPStatus.FORBIDDEN, b"Forbidden", "text/plain; charset=utf-8")
                return
            path = unquote(urlsplit(self.path).path)
            if path == "/qwebchannel.js":
                self._send(HTTPStatus.OK, server.channel_script, "text/javascript; charset=utf-8")
            elif path.startswith(URL_PREFIX):
                self._asset(path)
            elif path.startswith("/desktop/staged/"):
                self._staged(path)
            else:
                self._static("/desktop.html" if path in {"/", "/index.html"} else path)

        def do_POST(self) -> None:  # noqa: N802
            if not self._allowed_host() or not self._same_origin():
                self._json(HTTPStatus.FORBIDDEN, {"error": "This request is not allowed."})
                return
            path = urlsplit(self.path).path
            if path == URL_PREFIX:
                self._upload()
            elif path.rstrip("/") == "/api/v1/assistant":
                self._read_body(MAX_UPLOAD)
                self._json(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    {"error": "The AI assistant is not available in Recommendica Desktop yet. Your paper is unchanged."},
                )
            else:
                self._not_found()

        def _read_body(self, limit: int) -> bytes | None:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None
            if length < 0 or length > limit:
                return None
            return self.rfile.read(length)

        def _upload(self) -> None:
            body = self._read_body(MAX_UPLOAD)
            if body is None:
                self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Images must be smaller than 15 MB."})
                return
            try:
                url = server.assets.put(_parse_upload(self.headers.get("Content-Type") or "", body))
            except AssetError as error:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
            self._json(HTTPStatus.CREATED, {"url": url})

        def _asset(self, path: str) -> None:
            file = server.assets.path_for(path)
            if file is None:
                self._not_found()
                return
            extension = file.suffix.lstrip(".")
            # An SVG opened on its own must not run scripts in this origin.
            extra = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"} if extension == "svg" else None
            self._send(HTTPStatus.OK, file.read_bytes(), TYPES[extension], cache="public, max-age=31536000, immutable", extra=extra)

        def _staged(self, path: str) -> None:
            parts = path.split("/")
            # ["", "desktop", "staged", token, index]
            if len(parts) != 5 or not parts[4].isdigit():
                self._not_found()
                return
            found = server.staged.get(parts[3], int(parts[4]))
            if found is None or not found[0].is_file():
                self._not_found()
                return
            file, media_type = found
            self._send(HTTPStatus.OK, file.read_bytes(), media_type or "application/octet-stream", cache="no-store")

        def _static(self, path: str) -> None:
            relative = path.lstrip("/")
            if not relative or "\x00" in relative:
                self._not_found()
                return
            target = (server.web_root / relative).resolve()
            if not target.is_relative_to(server.web_root) or not target.is_file():
                self._not_found()
                return
            media_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if media_type.startswith("text/") or media_type in {"application/json", "image/svg+xml"}:
                media_type += "; charset=utf-8"
            # Vite fingerprints everything under /assets/; the page itself must
            # always be fresh so an updated build is picked up.
            cache = "public, max-age=31536000, immutable" if relative.startswith("assets/") else "no-cache"
            self._send(HTTPStatus.OK, target.read_bytes(), media_type, cache=cache)

    return Handler
