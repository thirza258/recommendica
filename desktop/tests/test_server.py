"""The loopback server behind the editor page."""

from __future__ import annotations

import http.client
import json
import os
from pathlib import Path

import pytest

from conftest import PNG
from recommendica_desktop.assets import AssetStore
from recommendica_desktop.server import DesktopServer

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><script>alert(1)</script></svg>'


@pytest.fixture
def server(tmp_path: Path):
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "desktop.html").write_text("<!doctype html><title>Recommendica</title>")
    (web / "assets" / "app-123.js").write_text("console.log('app')")
    (tmp_path / "secret.txt").write_text("outside the web root")
    os.symlink(tmp_path / "secret.txt", web / "link.txt")
    running = DesktopServer(web, AssetStore(tmp_path / "assets-store"), b"// qwebchannel", preferred_port=0)
    running.start()
    yield running
    running.stop()


def request(server: DesktopServer, method: str, path: str, *, body: bytes | None = None, headers: dict[str, str] | None = None):
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    connection.request(method, path, body=body, headers={"Host": f"127.0.0.1:{server.port}", **(headers or {})})
    response = connection.getresponse()
    data = response.read()
    connection.close()
    return response, data


def upload(server: DesktopServer, data: bytes, *, origin: str | None = None):
    boundary = "recommendica-test-boundary"
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="figure"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()
        + data
        + f"\r\n--{boundary}--\r\n".encode()
    )
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}", "Origin": origin or server.origin}
    return request(server, "POST", "/api/v1/assets/", body=body, headers=headers)


def test_serves_the_page_and_the_channel_script(server):
    response, data = request(server, "GET", "/")
    assert response.status == 200 and b"<title>Recommendica</title>" in data
    assert response.getheader("Cache-Control") == "no-cache"
    response, data = request(server, "GET", "/assets/app-123.js")
    assert response.getheader("Content-Type").startswith("text/javascript") and "immutable" in response.getheader("Cache-Control")
    response, data = request(server, "GET", "/qwebchannel.js")
    assert data == b"// qwebchannel"


def test_other_hosts_are_refused(server):
    """A DNS-rebinding page arrives with its own name in Host."""
    response, _ = request(server, "GET", "/", headers={"Host": f"attacker.example:{server.port}"})
    assert response.status == 403
    response, _ = request(server, "GET", "/", headers={"Host": f"localhost:{server.port}"})
    assert response.status == 200


@pytest.mark.parametrize("path", ["/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/link.txt", "/missing.js", "/desktop.html%00.js"])
def test_nothing_outside_the_web_root_is_served(server, path):
    response, data = request(server, "GET", path)
    assert response.status == 404 and b"outside" not in data


def test_figures_upload_and_come_back(server):
    response, data = upload(server, PNG)
    assert response.status == 201
    url = json.loads(data)["url"]
    assert url.startswith("/api/v1/assets/") and url.endswith(".png")
    response, data = request(server, "GET", url)
    assert response.status == 200 and data == PNG and response.getheader("Content-Type") == "image/png"


def test_an_svg_figure_cannot_run_scripts(server):
    response, data = upload(server, SVG)
    url = json.loads(data)["url"]
    response, _ = request(server, "GET", url)
    assert "sandbox" in response.getheader("Content-Security-Policy")


def test_uploads_that_are_not_images_or_from_other_sites_are_refused(server):
    response, data = upload(server, b"MZ\x90\x00 not an image")
    assert response.status == 400 and "PNG" in json.loads(data)["error"]
    response, _ = upload(server, PNG, origin="https://attacker.example")
    assert response.status == 403


def test_the_assistant_says_it_is_not_available(server):
    response, data = request(server, "POST", "/api/v1/assistant/", body=b"{}", headers={"Content-Type": "application/json"})
    assert response.status == 503 and "not available" in json.loads(data)["error"]


def test_staged_imports_are_served_only_by_their_token(server, tmp_path):
    picked = tmp_path / "paper.docx"
    picked.write_bytes(b"PK fake docx")
    token = server.staged.stage([("paper.docx", picked, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")])
    response, data = request(server, "GET", f"/desktop/staged/{token}/0")
    assert response.status == 200 and data == b"PK fake docx" and response.getheader("Cache-Control") == "no-store"
    assert request(server, "GET", f"/desktop/staged/{token}/1")[0].status == 404
    assert request(server, "GET", "/desktop/staged/not-a-token/0")[0].status == 404
    server.staged.release(token)
    assert request(server, "GET", f"/desktop/staged/{token}/0")[0].status == 404
