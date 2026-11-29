import sqlite3
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient


@pytest.fixture
def bridge_app(monkeypatch, tmp_path):
    profiles = Path(__file__).resolve().parents[1] / "models/profiles.json"
    monkeypatch.setenv("PROFILES_PATH", str(profiles))
    from controller import bridge

    monkeypatch.setattr(bridge, "DB", str(tmp_path / "ledger.sqlite"))
    return bridge


def test_provider_reservations_share_monthly_allowance(monkeypatch, bridge_app):
    bridge = bridge_app
    monkeypatch.setenv("MONTHLY_COMPUTE_LIMIT", "15")
    bridge.reserve("modal", 10, 15)
    with pytest.raises(HTTPException) as denied:
        bridge.reserve("vast", 6, 15)
    assert denied.value.status_code == 429
    with pytest.raises(HTTPException):
        bridge.reserve("modal", 1, 10)
    bridge.reserve("vast", 5, 15)
    with sqlite3.connect(bridge.DB) as ledger:
        assert ledger.execute("SELECT SUM(amount) FROM reservations").fetchone()[0] == 15

def test_modal_only_session_without_cluster(monkeypatch, bridge_app):
    monkeypatch.setenv("BRIDGE_MODAL_ONLY", "1")
    monkeypatch.setenv("BRIDGE_KEY", "offline-test")
    monkeypatch.setattr(bridge_app, "AUTO", False)
    with TestClient(bridge_app.app, headers={"Authorization": "Bearer offline-test"}) as client:
        assert client.get("/general/v1/models").json()["data"][0]["id"] == "general"
        assert client.post("/quality-vast/v1/chat/completions", json={}).status_code == 503
    assert not Path(bridge_app.DB).exists()
