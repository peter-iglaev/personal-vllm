import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
CHAT = "/general/v1/chat/completions"


@pytest.fixture
def relay(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.setenv("PROFILES_PATH", str(ROOT / "models/profiles.json"))
    from controller import bridge

    monkeypatch.setattr(bridge, "DB", str(tmp_path / "ledger.sqlite"))
    monkeypatch.setenv("BRIDGE_KEY", "local-test")
    monkeypatch.setenv("MODAL_GENERAL_URL", "https://test.modal.run")
    monkeypatch.setenv("MODAL_PROXY_KEY", "test-key")
    monkeypatch.setenv("MODAL_PROXY_SECRET", "test-secret")
    return TestClient(bridge.app, headers={"Authorization": "Bearer local-test"})


@pytest.mark.parametrize("body", [
    b"{", b"[]", b'{"max_tokens":0}', b'{"max_tokens":true}',
    b'{"max_completion_tokens":0,"max_tokens":5}', b'{"max_tokens":4097}',
    b'{"n":true}', b'{"n":1.0}',
])
def test_invalid_request_precedes_admission(relay, tmp_path, body):
    assert relay.post(CHAT, content=body).status_code == 400
    assert not (tmp_path / "ledger.sqlite").exists()


def mock_backend(monkeypatch, handler):
    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(
        transport=httpx.MockTransport(handler), **kw))


@pytest.mark.parametrize(("limits", "expected"), [
    ({}, 4096), ({"max_tokens": 1}, 1),
    ({"max_completion_tokens": None, "max_tokens": 12}, 12),
    ({"max_completion_tokens": 7, "max_tokens": 20}, 7),
])
def test_modal_result(relay, monkeypatch, limits, expected):
    calls = []

    def handler(request):
        calls.append(request.method)
        assert request.headers["Modal-Key"] == "test-key"
        if request.method == "POST":
            assert json.loads(request.content) == {"max_tokens": expected, "model": "general"}
            return httpx.Response(303, headers={"location": "?result=1"})
        assert request.url == "https://test.modal.run/v1/chat/completions?result=1"
        return httpx.Response(200, json={"id": "result"})

    mock_backend(monkeypatch, handler)
    response = relay.post(CHAT, json=limits)
    assert response.status_code == 200
    assert response.json() == {"id": "result"}
    assert calls == ["POST", "GET"]


@pytest.mark.parametrize("location", [
    "", "http://test.modal.run/result", "https://test.modal.run:8443/result",
    "https://other.modal.run/result", "https://user@test.modal.run/result",
])
def test_reject_redirect_before_forwarding(relay, monkeypatch, location):
    def handler(request):
        assert request.method == "POST"
        return httpx.Response(303, headers={"location": location})

    mock_backend(monkeypatch, handler)
    assert relay.post(CHAT, json={}).status_code == 502
