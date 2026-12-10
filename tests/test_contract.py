from fastapi.testclient import TestClient

from app.main import app
from app.store import STORE


client = TestClient(app)


def setup_function():
    STORE.reset()


def test_healthz_and_metadata():
    health = client.get("/v1/healthz")
    assert health.status_code == 200
    assert health.json()["contexts_loaded"] == {
        "category": 0, "merchant": 0, "customer": 0, "trigger": 0
    }
    assert client.get("/v1/metadata").status_code == 200


def test_context_idempotency_and_invalid_scope():
    body = {"scope": "merchant", "context_id": "m1", "version": 1,
            "payload": {"merchant_id": "m1"}}
    first = client.post("/v1/context", json=body)
    assert first.status_code == 200
    second = client.post("/v1/context", json=body)
    assert second.status_code == 409
    assert second.json()["reason"] == "stale_version"

    invalid = client.post("/v1/context", json={
        "scope": "unknown", "context_id": "x", "version": 1, "payload": {}
    })
    assert invalid.status_code == 400
    assert invalid.json()["reason"] == "invalid_scope"


def test_tick_and_reply_safe_shapes():
    tick = client.post("/v1/tick", json={"now": "2026-12-10T00:00:00Z",
                                         "available_triggers": []})
    assert tick.status_code == 200
    assert tick.json() == {"actions": []}

    reply = client.post("/v1/reply", json={
        "conversation_id": "conv_unknown", "merchant_id": "m_unknown",
        "from_role": "merchant", "message": "Stop messaging me",
    })
    assert reply.status_code == 200
    assert reply.json()["action"] in {"send", "wait", "end"}
