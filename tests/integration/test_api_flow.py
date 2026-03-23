import json
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.common.bootstrap import get_container
from packages.common.config import get_settings


def test_end_to_end_flow(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("AUTONOMY_MODE", "approval")
    monkeypatch.setenv("CONNECTOR_DATA_DIR", str(Path("data/connectors").resolve()))
    get_container.cache_clear()
    get_settings.cache_clear()
    client = TestClient(create_app())
    sample = json.loads(Path("data/samples/site_001_ingest.json").read_text(encoding="utf-8"))

    ingest = client.post("/v1/state/ingest", json=sample)
    assert ingest.status_code == 202

    translated = client.post("/v1/state/translate", params={"site_id": "site_001"})
    assert translated.status_code == 200
    assert translated.json()["derived_state"]["data_quality"] == "good"

    plan = client.post(
        "/v1/plan",
        json={
            "site_id": "site_001",
            "snapshot_time": "2026-03-23T09:00:00+09:00",
            "objective_weights": {"cost": 0.5, "pv_payback": 0.25, "ess_utilization": 0.25},
            "planning_horizon_hours": 24,
        },
    )
    assert plan.status_code == 200
    assert len(plan.json()["candidate_plans"]) >= 2
    decision_id = plan.json()["decision_id"]
    actions = plan.json()["candidate_plans"][0]["actions"]

    policy = client.post(f"/v1/plan/{decision_id}/policy-check")
    assert policy.status_code == 202
    assert policy.json()["requires_human_approval"] is True

    execution = client.post(
        "/v1/actions/execute",
        json={"decision_id": decision_id, "actions": actions, "force_execute": True},
    )
    assert execution.status_code == 200
    assert execution.json()["status"] == "executed"

    evaluation = client.post("/v1/evaluations", json={"decision_id": decision_id})
    assert evaluation.status_code == 200

    dashboard = client.get("/v1/dashboard/summary")
    assert dashboard.status_code == 200
    assert dashboard.json()["incident_count"] >= 1
    assert dashboard.json()["pending_approvals"] >= 1

    summary = client.get("/v1/kpi/summary")
    assert summary.status_code == 200
    assert summary.json()["evaluation_count"] == 1
