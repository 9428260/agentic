from datetime import datetime

from packages.common.config import get_settings
from packages.domain.models import Asset, ForecastPoint, Site, SiteIngestRequest, TelemetryPoint
from packages.domain.services import StateTranslatorService


def test_state_translator_marks_poor_data_quality() -> None:
    translator = StateTranslatorService(get_settings())
    bundle = SiteIngestRequest(
        site=Site(site_id="site_001", contract_power_kw=300, reverse_power_limit_kw=30),
        assets=[Asset(asset_id="ess_01", site_id="site_001", asset_type="ess", capacity_kw=50)],
        telemetry=[
            TelemetryPoint(
                timestamp=datetime.fromisoformat("2026-03-23T09:00:00+09:00"),
                site_id="site_001",
                load_kw=100,
                pv_kw=10,
                ess_soc=0.11,
                grid_import_kw=90,
                grid_export_kw=0,
                meter_quality_score=0.4,
            )
        ],
        forecasts=[
            ForecastPoint(
                timestamp=datetime.fromisoformat("2026-03-23T15:00:00+09:00"),
                horizon_slot=1,
                load_forecast_kw=140,
                pv_forecast_kw=20,
                price_buy_forecast=210,
                price_sell_forecast=30,
                confidence=0.5,
            )
        ],
    )

    snapshot = translator.translate(bundle)
    assert snapshot.derived_state.data_quality == "poor"
    assert "soc_near_min" in snapshot.derived_state.risk_summary
