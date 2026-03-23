from datetime import datetime

from packages.domain.models import Action, CandidatePlan, ObjectiveWeights, PlanResponse
from packages.domain.services import CriticService


def test_critic_prefers_lower_degradation_when_value_is_close() -> None:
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
                strategy="aggressive",
                actions=[
                    Action(
                        asset_id="ess_01",
                        action_type="set_power",
                        value_kw=-40,
                        start_time=datetime.fromisoformat("2026-03-23T15:00:00+09:00"),
                        end_time=datetime.fromisoformat("2026-03-23T16:00:00+09:00"),
                    )
                ],
                expected_effect={"cost_saving_krw": 12000, "peak_reduction_kw": 40, "degradation_cost_krw": 8000},
                assumptions=[],
                confidence=0.85,
            ),
            CandidatePlan(
                plan_id="plan_b",
                strategy="balanced",
                actions=[
                    Action(
                        asset_id="ess_01",
                        action_type="set_power",
                        value_kw=-25,
                        start_time=datetime.fromisoformat("2026-03-23T15:00:00+09:00"),
                        end_time=datetime.fromisoformat("2026-03-23T16:00:00+09:00"),
                    )
                ],
                expected_effect={"cost_saving_krw": 11500, "peak_reduction_kw": 25, "degradation_cost_krw": 1500},
                assumptions=[],
                confidence=0.88,
            ),
        ],
    )

    critic = CriticService()
    assert critic.choose_recommended_plan(decision) == "plan_b"
