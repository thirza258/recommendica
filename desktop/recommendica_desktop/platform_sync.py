"""Synchronization client for the Recommendica research platform.

The desktop shell stays local-first. This module is the bridge to the shared
API: it authenticates, pulls project changes into a local JSON cache, and
pushes queued notes/annotations/manuscript checkpoints using the same resource
identifiers and conflict envelopes as the web workspace.

It deliberately uses only the standard library so it can be tested and used
from a headless environment. The PyQt UI can call these methods without
reimplementing any business rules.

Security notes:

* the token is stored with user-only permissions where the platform supports it;
* a pull never deletes a local file: deletions are explicit operations that the
  UI must confirm;
* conflicts are kept in the cache and surfaced, never overwritten silently.
"""

from __future__ import annotations

import json
import os
import stat
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class PlatformError(RuntimeError):
    def __init__(self, message: str, status: int = 0, payload: Any = None):
        super().__init__(message)
        self.status = status
        self.payload = payload


def default_state_dir() -> Path:
    configured = os.environ.get("RECOMMENDICA_STATE_DIR")
    if configured:
        return Path(configured).expanduser()
    home = Path(os.environ.get("RECOMMENDICA_HOME", Path.home() / "Recommendica"))
    return home / ".platform"


@dataclass
class PlatformClient:
    base_url: str = field(
        default_factory=lambda: os.environ.get(
            "RECOMMENDICA_PLATFORM_URL", "http://localhost:8000"
        ).rstrip("/")
    )
    token: str = field(
        default_factory=lambda: os.environ.get("RECOMMENDICA_PLATFORM_TOKEN", "")
    )
    timeout: float = 30.0

    # ── HTTP ────────────────────────────────────────────────────────────────
    def _request(self, method: str, path: str, body: Any = None) -> Any:
        url = f"{self.base_url}{path}"
        data = None
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Token {self.token}"
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            payload = None
            try:
                payload = json.loads(exc.read().decode("utf-8"))
            except Exception:
                payload = None
            message = (
                payload.get("error")
                if isinstance(payload, dict) and payload.get("error")
                else f"HTTP {exc.code}"
            )
            raise PlatformError(str(message), status=exc.code, payload=payload) from exc
        except urllib.error.URLError as exc:
            raise PlatformError(f"Cannot reach the platform: {exc.reason}") from exc

    # ── Authentication ──────────────────────────────────────────────────────
    def login(self, email: str, password: str) -> str:
        result = self._request(
            "POST", "/api/v1/auth/login/", {"email": email, "password": password}
        )
        self.token = result["token"]
        self.save_token()
        return self.token

    def me(self) -> dict:
        return self._request("GET", "/api/v1/auth/me/")

    def logout(self) -> None:
        try:
            self._request("POST", "/api/v1/auth/logout/", {})
        finally:
            self.token = ""
            self.save_token()

    # ── Projects and sync ───────────────────────────────────────────────────
    def projects(self) -> list[dict]:
        page = self._request("GET", "/api/v1/projects/?archived=0")
        return page.get("results", [])

    def push(self, project_id: str, changes: list[dict], device_id: str) -> dict:
        return self._request(
            "POST",
            "/api/v1/sync/push/",
            {"project_id": project_id, "device_id": device_id, "changes": changes},
        )

    def pull(self, project_id: str, since: str = "") -> dict:
        query = urllib.parse.urlencode(
            {"project_id": project_id, **({"since": since} if since else {})}
        )
        return self._request("GET", f"/api/v1/sync/pull/?{query}")

    # ── Token storage ───────────────────────────────────────────────────────
    @property
    def state_dir(self) -> Path:
        return default_state_dir()

    @property
    def token_path(self) -> Path:
        return self.state_dir / "token"

    def load_token(self) -> str:
        try:
            self.token = self.token_path.read_text(encoding="utf-8").strip()
        except OSError:
            self.token = ""
        return self.token

    def save_token(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        path = self.token_path
        if self.token:
            path.write_text(self.token, encoding="utf-8")
            try:
                path.chmod(stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
        else:
            path.unlink(missing_ok=True)


@dataclass
class SyncCache:
    """Local JSON cache of server state; never deletes local files on pull."""

    path: Path = field(default_factory=lambda: default_state_dir() / "sync-cache.json")
    data: dict = field(default_factory=dict)

    def load(self) -> dict:
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.data = {"projects": {}, "changes": {}, "conflicts": []}
        self.data.setdefault("projects", {})
        self.data.setdefault("changes", {})
        self.data.setdefault("conflicts", [])
        return self.data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        temporary.replace(self.path)

    def apply_pull(self, project_id: str, response: dict) -> dict:
        """Merge pulled changes and record conflicts for UI resolution."""
        self.load()
        project = self.data["projects"].setdefault(project_id, {"entities": {}, "cursor": ""})
        applied = 0
        conflicts = 0
        for change in response.get("changes", []):
            key = f"{change.get('entity_type')}:{change.get('entity_id')}"
            status = change.get("status")
            if status == "conflict":
                conflicts += 1
                self.data["conflicts"].append(
                    {"project_id": project_id, **change}
                )
                continue
            if status != "applied":
                continue
            entity = project["entities"].setdefault(key, {})
            entity.update(
                {
                    "payload": change.get("payload") or {},
                    "server_version": change.get("server_version"),
                    "operation": change.get("operation"),
                    "updated_at": change.get("created_at"),
                }
            )
            applied += 1
        project["cursor"] = response.get("server_time", project.get("cursor", ""))
        self.save()
        return {"applied": applied, "conflicts": conflicts, "cursor": project["cursor"]}


def _device_id() -> str:
    for env_name in ("RECOMMENDICA_DEVICE_ID", "HOSTNAME"):
        value = os.environ.get(env_name)
        if value:
            return f"desktop-{value}"[:120]
    return "desktop-local"


def main(argv: list[str] | None = None) -> int:
    """Small headless CLI used by tests and by the desktop shell."""
    import argparse

    parser = argparse.ArgumentParser(description="Recommendica desktop sync client")
    parser.add_argument("command", choices=["login", "projects", "pull", "push-note"])
    parser.add_argument("--server", default=None)
    parser.add_argument("--email", default="")
    parser.add_argument("--password", default="")
    parser.add_argument("--project", default="")
    parser.add_argument("--title", default="Desktop note")
    parser.add_argument("--content", default="")
    parser.add_argument("--entity-id", default="")
    arguments = parser.parse_args(argv)

    client = PlatformClient(base_url=(arguments.server or PlatformClient().base_url))
    if not client.token:
        client.load_token()
    if arguments.command == "login":
        client.login(arguments.email, arguments.password)
        print("Logged in.")
        return 0
    if arguments.command == "projects":
        for project in client.projects():
            print(f"{project['id']}  {project['title']}")
        return 0
    if arguments.command == "pull":
        cache = SyncCache()
        since = ""
        cache.load()
        if arguments.project in cache.data["projects"]:
            since = cache.data["projects"][arguments.project].get("cursor", "")
        response = client.pull(arguments.project, since=since)
        print(cache.apply_pull(arguments.project, response))
        return 0
    if arguments.command == "push-note":
        if not arguments.entity_id:
            parser.error("--entity-id is required for push-note")
        change = {
            "client_change_id": f"note-{arguments.entity_id}-{uuid.uuid4().hex}",
            "entity_type": "note",
            "entity_id": arguments.entity_id,
            "operation": "upsert",
            "payload": {"title": arguments.title, "content": arguments.content},
        }
        print(client.push(arguments.project, [change], _device_id()))
        return 0
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())