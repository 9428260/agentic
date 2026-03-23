from __future__ import annotations

from datetime import timedelta

from packages.domain.models import Action, CandidatePlan, SiteIngestRequest, StateSnapshot
from packages.tools.degradation_tool.service import DegradationEstimator


class OptimizerTool:
    def __init__(self, degradation_estimator: DegradationEstimator) -> None:
        self.degradation_estimator = degradation_estimator

    def build_candidate_plans(
        self,
        snapshot: StateSnapshot,
        bundle: SiteIngestRequest,
        strategy_focus: str,
    ) -> list[CandidatePlan]:
        ess_asset = next((asset for asset in bundle.assets if asset.asset_type == "ess"), None)
        asset_id = ess_asset.asset_id if ess_asset else "ess_mock"
        ess_kw = ess_asset.capacity_kw if ess_asset and ess_asset.capacity_kw else 0.0
        health = ess_asset.health_score if ess_asset else 1.0
        forecasts = sorted(bundle.forecasts, key=lambda item: item.timestamp)
        if not forecasts:
            return [
                CandidatePlan(
                    plan_id="plan_hold",
                    strategy="safe_hold",
                    actions=[
                        Action(
                            asset_id=asset_id,
                            action_type="hold",
                            value_kw=0.0,
                            start_time=snapshot.snapshot_time,
                            end_time=snapshot.snapshot_time + timedelta(hours=1),
                            safety_bounds={"soc_min": 0.1, "soc_max": 0.9},
                        )
                    ],
                    expected_effect={"cost_saving_krw": 0.0, "peak_reduction_kw": 0.0, "degradation_cost_krw": 0.0},
                    assumptions=["forecast unavailable, hold position"],
                    confidence=snapshot.derived_state.confidence_score,
                    risk_flags=list(snapshot.derived_state.risk_summary),
                )
            ]

        high_price = max(forecasts, key=lambda item: item.price_buy_forecast)
        low_price = min(forecasts, key=lambda item: item.price_buy_forecast)
        high_pv = max(forecasts, key=lambda item: item.pv_forecast_kw - item.load_forecast_kw)
        plans: list[CandidatePlan] = []

        arbitrage_charge_kw = min(ess_kw, 25.0)
        arbitrage_discharge_kw = min(ess_kw, 25.0 if strategy_focus == "safe_mode" else 40.0)
        arbitrage_degradation = self.degradation_estimator.estimate_cycle_cost_krw(
            energy_kwh=arbitrage_charge_kw + arbitrage_discharge_kw,
            health_score=health,
        )
        arbitrage_value = max((high_price.price_buy_forecast - low_price.price_buy_forecast) * arbitrage_discharge_kw, 0.0) * 0.65
        plans.append(
            CandidatePlan(
                plan_id="plan_arbitrage",
                strategy="price_arbitrage",
                actions=[
                    Action(
                        asset_id=asset_id,
                        action_type="set_power",
                        value_kw=arbitrage_charge_kw,
                        start_time=low_price.timestamp,
                        end_time=low_price.timestamp + timedelta(hours=1),
                        safety_bounds={"soc_min": 0.1, "soc_max": 0.9},
                    ),
                    Action(
                        asset_id=asset_id,
                        action_type="set_power",
                        value_kw=-arbitrage_discharge_kw,
                        start_time=high_price.timestamp,
                        end_time=high_price.timestamp + timedelta(hours=1),
                        safety_bounds={"soc_min": 0.15, "soc_max": 0.9},
                    ),
                ],
                expected_effect={
                    "cost_saving_krw": round(arbitrage_value - arbitrage_degradation, 2),
                    "peak_reduction_kw": float(arbitrage_discharge_kw),
                    "degradation_cost_krw": arbitrage_degradation,
                },
                assumptions=["buy low and discharge at price peak"],
                confidence=min(snapshot.derived_state.confidence_score, 0.9),
                risk_flags=list(snapshot.derived_state.risk_summary),
            )
        )

        if high_pv.pv_forecast_kw > high_pv.load_forecast_kw or snapshot.derived_state.pv_surplus_probability >= 0.4:
            pv_charge_kw = min(ess_kw, 30.0)
            pv_discharge_kw = min(ess_kw, 35.0)
            pv_degradation = self.degradation_estimator.estimate_cycle_cost_krw(
                energy_kwh=pv_charge_kw + pv_discharge_kw,
                health_score=health,
            )
            pv_capture_value = max(high_pv.pv_forecast_kw - high_pv.load_forecast_kw, 0.0) * 120.0
            peak_value = max(high_price.price_buy_forecast - 100.0, 0.0) * pv_discharge_kw * 0.45
            plans.append(
                CandidatePlan(
                    plan_id="plan_pv_peak",
                    strategy="charge_then_peak_shave",
                    actions=[
                        Action(
                            asset_id=asset_id,
                            action_type="set_power",
                            value_kw=pv_charge_kw,
                            start_time=high_pv.timestamp,
                            end_time=high_pv.timestamp + timedelta(hours=1),
                            safety_bounds={"soc_min": 0.1, "soc_max": 0.9},
                        ),
                        Action(
                            asset_id=asset_id,
                            action_type="set_power",
                            value_kw=-pv_discharge_kw,
                            start_time=high_price.timestamp,
                            end_time=high_price.timestamp + timedelta(hours=1),
                            safety_bounds={"soc_min": 0.15, "soc_max": 0.9},
                        ),
                    ],
                    expected_effect={
                        "cost_saving_krw": round(pv_capture_value + peak_value - pv_degradation, 2),
                        "peak_reduction_kw": float(pv_discharge_kw),
                        "degradation_cost_krw": pv_degradation,
                    },
                    assumptions=["capture PV surplus before peak window discharge"],
                    confidence=min(snapshot.derived_state.confidence_score + 0.02, 0.92),
                    risk_flags=list(snapshot.derived_state.risk_summary),
                )
            )

        plans.append(
            CandidatePlan(
                plan_id="plan_hold",
                strategy="safe_hold",
                actions=[
                    Action(
                        asset_id=asset_id,
                        action_type="hold",
                        value_kw=0.0,
                        start_time=snapshot.snapshot_time,
                        end_time=snapshot.snapshot_time + timedelta(hours=1),
                        safety_bounds={"soc_min": 0.1, "soc_max": 0.9},
                    )
                ],
                expected_effect={"cost_saving_krw": 0.0, "peak_reduction_kw": 0.0, "degradation_cost_krw": 0.0},
                assumptions=["fallback hold plan"],
                confidence=snapshot.derived_state.confidence_score,
                risk_flags=list(snapshot.derived_state.risk_summary),
            )
        )
        return plans
