from datetime import datetime, timezone

from packages.agents.deepagents_runtime import DeepAgentsPlannerRuntime
from packages.common.config import get_settings
from packages.domain.models import (
    AgentProtocolMessage,
    CurrentState,
    DerivedState,
    EvaluationRecord,
    IncidentRecord,
    ObjectiveContext,
    ScenarioDefinition,
    StateSnapshot,
)
from packages.memory.embedding_service import DeterministicEmbeddingService
from packages.memory.recall_service import SemanticRecallService
from packages.memory.service import VectorMemoryService
from packages.memory.vector_store import LocalVectorStore


class CaptureAzureClient:
    enabled = True

    def __init__(self) -> None:
        self.payloads = []

    def plan_recommendation(self, payload: dict) -> dict | None:
        self.payloads.append(payload)
        if payload.get("mode") == "deepagents_execution_graph":
            return {
                "planner_summary": "semantic recall test graph",
                "tasks": [
                    {"agent_name": "goal_interpreter", "title": "Goal", "rationale": "start", "depends_on": []},
                    {"agent_name": "planner", "title": "Plan", "rationale": "plan", "depends_on": ["goal_interpreter"]},
                    {"agent_name": "policy", "title": "Policy", "rationale": "guard", "depends_on": ["planner"]},
                ],
            }
        return {"wave_summary": "test", "selected_agents": ["planner"], "deferred_agents": []}


def _snapshot() -> StateSnapshot:
    return StateSnapshot(
        snapshot_time=datetime.fromisoformat("2026-03-24T09:00:00+09:00"),
        site_id="site_001",
        current_state=CurrentState(
            load_kw=120,
            pv_kw=20,
            grid_import_kw=100,
            grid_export_kw=0,
            ess_soc=0.5,
            ess_available_charge_kw=50,
            ess_available_discharge_kw=50,
        ),
        derived_state=DerivedState(
            net_load_kw=100,
            predicted_peak_window=["16:00", "17:00"],
            pv_surplus_probability=0.2,
            data_quality="good",
            confidence_score=0.9,
            risk_summary=["price_spike_expected"],
            action_affordance=["charge", "discharge"],
        ),
        objective_context=ObjectiveContext(
            cost_priority=0.6,
            pv_payback_priority=0.2,
            ess_utilization_priority=0.2,
            strategy_focus="cost_saving",
        ),
    )


def test_semantic_recall_service_indexes_multiple_artifact_types() -> None:
    recall = SemanticRecallService(
        VectorMemoryService(
            embedding_service=DeterministicEmbeddingService(16),
            vector_store=LocalVectorStore(),
            top_k=5,
        )
    )
    recall.index_protocol_message(
        AgentProtocolMessage(
            created_at=datetime.now(timezone.utc),
            run_id="run_1",
            decision_id="dec_1",
            from_agent="planner",
            to_agent="policy",
            message_type="approval_request",
            summary="Planner asked for approval on high-value arbitrage",
            payload={"strategy": "charge_then_peak_shave"},
        ),
        site_id="site_001",
    )
    recall.index_evaluation(
        EvaluationRecord(
            decision_id="dec_1",
            expected_vs_actual_gap={"expected_cost_saving_krw": 1000.0, "actual_cost_saving_krw": 1200.0, "gap_krw": 200.0},
            kpi_delta={"cost_saving_krw": 1200.0},
            lessons_learned=["preserve reserve for price spike"],
        ),
        site_id="site_001",
        strategy="charge_then_peak_shave",
    )
    recall.index_incident(
        IncidentRecord(
            incident_type="policy_violation",
            severity="high",
            site_id="site_001",
            message="projected export exceeds reverse power limit",
            created_at=datetime.now(timezone.utc),
            context={"rule": "reverse_power_limit"},
        )
    )

    results = recall.recall_for_snapshot(_snapshot(), limit=5)

    assert results
    artifact_types = {item["payload"]["artifact_type"] for item in results}
    assert "protocol_message" in artifact_types
    assert "evaluation" in artifact_types


def test_deepagents_runtime_includes_semantic_recall_in_payload() -> None:
    settings = get_settings().model_copy(update={"deepagents_enabled": True, "planner_backend": "deepagents"})
    client = CaptureAzureClient()
    recall = SemanticRecallService(
        VectorMemoryService(
            embedding_service=DeterministicEmbeddingService(16),
            vector_store=LocalVectorStore(),
            top_k=5,
        )
    )
    recall.index_evaluation(
        EvaluationRecord(
            decision_id="dec_1",
            expected_vs_actual_gap={"expected_cost_saving_krw": 1000.0, "actual_cost_saving_krw": 900.0, "gap_krw": -100.0},
            kpi_delta={"cost_saving_krw": 900.0},
            lessons_learned=["realized value underperformed expectation"],
        ),
        site_id="site_001",
        strategy="safe_hold",
    )
    runtime = DeepAgentsPlannerRuntime(settings, client, semantic_recall_service=recall)

    runtime.recommend_execution_graph(
        _snapshot(),
        _snapshot().objective_context,
        ScenarioDefinition(
            scenario_id="tou_optimization",
            name="TOU Optimization",
            description="test",
            preferred_agents=["goal_interpreter", "planner", "policy"],
            trigger="tou_schedule",
            strategy_focus="cost_saving",
        ),
        memory_hints=[],
        draft_tasks=[],
        protocol_messages=[],
    )

    assert client.payloads
    assert client.payloads[0]["semantic_recall"]
