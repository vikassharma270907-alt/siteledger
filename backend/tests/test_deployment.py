"""Deployment wiring: MCP DNS-rebinding allowlist and the same-origin operator UI."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import mount_operator_ui
from app.mcp_server import deployment_transport_allowlist

COMMITTED_WEB_DIR = Path(__file__).resolve().parents[1] / "web"


def test_allowlist_defaults_to_local_hosts_only() -> None:
    hosts, origins = deployment_transport_allowlist({})
    assert "localhost:*" in hosts
    assert "testserver" in hosts
    assert "http://localhost:*" in origins
    assert not any("onrender.com" in host for host in hosts)


def test_allowlist_adds_only_the_deployment_hostnames() -> None:
    hosts, origins = deployment_transport_allowlist(
        {
            "RENDER_EXTERNAL_HOSTNAME": "siteledger-api.onrender.com",
            "SITELEDGER_ALLOWED_HOSTS": " https://Demo.Example.com/ , ,siteledger-api.onrender.com",
        }
    )
    assert "siteledger-api.onrender.com" in hosts
    assert "demo.example.com" in hosts
    assert hosts.count("siteledger-api.onrender.com") == 1
    assert "https://siteledger-api.onrender.com" in origins
    assert "https://demo.example.com" in origins
    assert "evil.example.com" not in hosts
    assert "" not in hosts


def test_operator_ui_routes_only_build_files(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><div id=root></div>", encoding="utf-8")
    (tmp_path / "assets" / "index-abc.js").write_text("console.log('ok')", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg/>", encoding="utf-8")

    ui = FastAPI()

    @ui.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    assert mount_operator_ui(ui, tmp_path) is True
    client = TestClient(ui)
    assert "id=root" in client.get("/").text
    assert client.get("/assets/index-abc.js").status_code == 200
    assert client.get("/favicon.svg").status_code == 200
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/not-a-build-file").status_code == 404
    assert client.get("/assets/../index.html").status_code in (200, 404)


def test_operator_ui_skipped_without_a_build(tmp_path: Path) -> None:
    ui = FastAPI()
    assert mount_operator_ui(ui, tmp_path) is False
    assert TestClient(ui).get("/").status_code == 404


@pytest.mark.skipif(
    not (COMMITTED_WEB_DIR / "index.html").is_file(), reason="operator UI bundle not built"
)
def test_committed_bundle_calls_the_api_on_its_own_origin() -> None:
    bundle = "".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in (COMMITTED_WEB_DIR / "assets").glob("*.js")
    )
    assert "/api/health" in bundle
    assert "localhost:8000" not in bundle
