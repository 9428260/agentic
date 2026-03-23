from pathlib import Path

from fastapi.testclient import TestClient

from apps.dashboard_backend.main import create_app
from packages.common.bootstrap import get_container
from packages.common.config import get_settings


def test_dashboard_demo_run_exposes_timeline_and_kpi(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("AUTONOMY_MODE", "approval")
    monkeypatch.setenv("CONNECTOR_DATA_DIR", str(Path("data/connectors").resolve()))
    get_container.cache_clear()
    get_settings.cache_clear()

    client = TestClient(create_app())

    page = client.get("/")
    assert page.status_code == 200
    assert "Energy Control Console" in page.text

    scenarios = client.get("/scenarios")
    assert scenarios.status_code == 200
    assert len(scenarios.json()) >= 3

    run = client.post(
        "/demo/run/start",
        json={
            "site_id": "site_001",
            "sample_path": "data/samples/site_001_ingest.json",
            "force_execute": True,
            "scenario_id": "dr_event_response",
        },
    )
    assert run.status_code == 200
    body = run.json()
    assert "run_id" in body

    latest = None
    for _ in range(20):
        latest = client.get(f"/timeline/{body['run_id']}")
        assert latest.status_code == 200
        if latest.json()["status"] in {"completed", "failed"}:
            break
    assert latest is not None
    assert latest.json()["status"] == "completed"
    assert len(latest.json()["events"]) >= 5
    assert latest.json()["scenario_id"] == "dr_event_response"
    assert "market_agent" in latest.json()["active_agents"]
    assert len(latest.json()["protocol_messages"]) >= 3
    assert "semantic_recall" in latest.json()

    protocol = client.get(f"/protocol/{body['run_id']}")
    assert protocol.status_code == 200
    protocol_messages = protocol.json()
    assert any(message["from_agent"] == "planner" and message["to_agent"] == "policy" for message in protocol_messages)
    assert any(message["from_agent"] == "executor" and message["to_agent"] == "evaluator" for message in protocol_messages)

    kpi = client.get("/kpi")
    assert kpi.status_code == 200
    assert kpi.json()["evaluation_count"] >= 1
