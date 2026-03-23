from datetime import datetime

from packages.domain.models import (
    Action,
    Asset,
    CandidatePlan,
    ObjectiveWeights,
    PlanResponse,
    Site,
    SiteIngestRequest,
    TelemetryPoint,
)
from packages.domain.services import PolicyEngine


def test_policy_rejects_discharge_below_min_soc() -> None:
    engine = PolicyEngine(
        {
            "ess": {"soc_min": 0.1, "max_charge_kw": 50, "max_discharge_kw": 50},
            "grid": {"contract_power_kw": 300, "reverse_power_limit_kw": 30},
            "economics": {"min_expected_value_krw": 0, "uncertainty_haircut_ratio": 0.2},
            "approval": {"require_human_if_expected_delta_krw_gt": 100000, "require_human_if_data_quality_below": 0.6},
        }
    )
    bundle = SiteIngestRequest(
        site=Site(site_id="site_001", contract_power_kw=300, reverse_power_limit_kw=30),
        assets=[Asset(asset_id="ess_01", site_id="site_001", asset_type="ess", capacity_kw=50)],
        telemetry=[
            TelemetryPoint(
                timestamp=datetime.fromisoformat("2026-03-23T09:00:00+09:00"),
                site_id="site_001",
                load_kw=100,
                pv_kw=10,
                ess_soc=0.1,
                grid_import_kw=90,
                grid_export_kw=0,
                meter_quality_score=0.9,
            )
        ],
        forecasts=[],
    )
    decision = PlanResponse(
        decision_id="dec_1",
        site_id="site_001",
        summary="test",
        recommended_plan_id="plan_a",
        objective_weights=ObjectiveWeights(),
        planning_horizon_hours=24,
        candidate_plans=[
            CandidatePlan(
                plan_id="plan_a",
                strategy="peak_shave",
                actions=[
                    Action(
                        asset_id="ess_01",
                        action_type="set_power",
                        value_kw=-20,
                        start_time=datetime.fromisoformat("2026-03-23T10:00:00+09:00"),
                        end_time=datetime.fromisoformat("2026-03-23T11:00:00+09:00"),
                        safety_bounds={"soc_min": 0.1, "soc_max": 0.9},
                    )
                ],
                expected_effect={"cost_saving_krw": 10000},
                assumptions=[],
                confidence=0.8,
            )
        ],
    )

    result = engine.evaluate(decision, bundle)
    assert result.status == "rejected"
    assert result.violations[0]["rule"] == "soc_min"
