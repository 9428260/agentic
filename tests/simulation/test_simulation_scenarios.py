import json
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.common.bootstrap import get_container
from packages.common.config import get_settings


def test_rtp_spike_replan_creates_decision(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("AUTONOMY_MODE", "bounded_autonomy")
    get_container.cache_clear()
    get_settings.cache_clear()
    client = TestClient(create_app())
    sample = json.loads(Path("data/samples/site_001_ingest.json").read_text(encoding="utf-8"))

    assert client.post("/v1/state/ingest", json=sample).status_code == 202
    replan = client.post(
        "/v1/replan",
        json={
            "site_id": "site_001",
            "trigger": "price_spike",
            "severity": "high",
            "trigger_time": "2026-03-23T13:15:00+09:00",
        },
    )
    assert replan.status_code == 200
    assert replan.json()["trigger"] == "price_spike"
    assert replan.json()["recommended_plan_id"] in {plan["plan_id"] for plan in replan.json()["candidate_plans"]}
