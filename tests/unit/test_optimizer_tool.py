from datetime import datetime

from packages.domain.models import Asset, ForecastPoint, Site, SiteIngestRequest, TelemetryPoint
from packages.domain.services import StateTranslatorService
from packages.common.config import get_settings
from packages.tools.degradation_tool.service import DegradationEstimator
from packages.tools.optimizer_tool.service import OptimizerTool


def test_optimizer_generates_multiple_candidates() -> None:
    bundle = SiteIngestRequest(
        site=Site(site_id="site_001", contract_power_kw=300, reverse_power_limit_kw=30),
        assets=[Asset(asset_id="ess_01", site_id="site_001", asset_type="ess", capacity_kw=50, health_score=0.95)],
        telemetry=[
            TelemetryPoint(
                timestamp=datetime.fromisoformat("2026-03-23T09:00:00+09:00"),
                site_id="site_001",
                load_kw=120,
                pv_kw=20,
                ess_soc=0.5,
                grid_import_kw=100,
                grid_export_kw=0,
                meter_quality_score=0.95,
            )
        ],
        forecasts=[
            ForecastPoint(
                timestamp=datetime.fromisoformat("2026-03-23T11:00:00+09:00"),
                horizon_slot=1,
                load_forecast_kw=100,
                pv_forecast_kw=140,
                price_buy_forecast=90,
                confidence=0.9,
            ),
            ForecastPoint(
                timestamp=datetime.fromisoformat("2026-03-23T16:00:00+09:00"),
                horizon_slot=2,
                load_forecast_kw=150,
                pv_forecast_kw=30,
                price_buy_forecast=220,
                confidence=0.87,
            ),
        ],
    )
    snapshot = StateTranslatorService(get_settings()).translate(bundle)
    optimizer = OptimizerTool(DegradationEstimator())

    plans = optimizer.build_candidate_plans(snapshot, bundle, "cost_saving")

    assert len(plans) >= 3
    assert any(plan.plan_id == "plan_pv_peak" for plan in plans)
    assert any(plan.plan_id == "plan_hold" for plan in plans)
