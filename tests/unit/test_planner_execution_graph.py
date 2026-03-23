from datetime import datetime

from packages.common.config import get_settings
from packages.domain.models import (
    Asset,
    ForecastPoint,
    ObjectiveContext,
    ScenarioDefinition,
    Site,
    SiteIngestRequest,
    TelemetryPoint,
)
from packages.domain.services import PlannerService, StateTranslatorService
from packages.tools.degradation_tool.service import DegradationEstimator
from packages.tools.optimizer_tool.service import OptimizerTool


class MockAzureGraphClient:
    def __init__(self, response: dict | None) -> None:
        self.response = response

    def plan_recommendation(self, payload: dict) -> dict | None:
        if payload.get("mode") == "execution_graph":
            return self.response
        return None


class MockDeepAgentsRuntime:
    def __init__(self, response: dict | None) -> None:
        self.response = response

    def recommend_execution_graph(self, *args, **kwargs) -> dict | None:
        return self.response


def _bundle() -> SiteIngestRequest:
    return SiteIngestRequest(
        site=Site(site_id="site_001", contract_power_kw=300, reverse_power_limit_kw=30),
        assets=[Asset(asset_id="ess_01", site_id="site_001", asset_type="ess", capacity_kw=50, health_score=0.96)],
        telemetry=[
            TelemetryPoint(
                timestamp=datetime.fromisoformat("2026-03-23T09:00:00+09:00"),
                site_id="site_001",
                load_kw=120,
                pv_kw=20,
                ess_soc=0.45,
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


def _scenario() -> ScenarioDefinition:
    return ScenarioDefinition(
        scenario_id="dr_event_response",
        name="DR Event Response",
        description="test",
        preferred_agents=["goal_interpreter", "market_agent", "planner", "critic", "policy", "human_interface", "executor", "evaluator"],
        trigger="dr_event",
        strategy_focus="dr_reserve",
    )


def test_planner_prefers_llm_execution_graph_when_valid() -> None:
    bundle = _bundle()
    snapshot = StateTranslatorService(get_settings()).translate(bundle)
    planner = PlannerService(
        get_settings(),
        {"name": "planner"},
        OptimizerTool(DegradationEstimator()),
        azure_openai_client=MockAzureGraphClient(
            {
                "planner_summary": "LLM graph selected compact control path",
                "tasks": [
                    {"agent_name": "market_agent", "title": "Assess DR value", "rationale": "DR is active", "depends_on": []},
                    {"agent_name": "planner", "title": "Generate adaptive plan", "rationale": "Need dynamic plan", "depends_on": ["market_agent"]},
                    {"agent_name": "policy", "title": "Validate plan", "rationale": "Safety constraints", "depends_on": ["planner"]},
                    {"agent_name": "human_interface", "title": "Prepare approval brief", "rationale": "Approval-aware path", "depends_on": ["policy"]},
                ],
            }
        ),
    )

    graph = planner.build_execution_graph(
        snapshot,
        ObjectiveContext(
            cost_priority=0.5,
            pv_payback_priority=0.25,
            ess_utilization_priority=0.25,
            strategy_focus="dr_reserve",
            external_signals={"dr_active": True},
        ),
        _scenario(),
        memory_hints=[],
    )

    assert graph.planner_summary == "LLM graph selected compact control path"
    assert [task.agent_name for task in graph.tasks] == ["market_agent", "planner", "policy", "human_interface"]
    assert graph.tasks[1].depends_on == [graph.tasks[0].task_id]
    assert graph.tasks[2].depends_on == [graph.tasks[1].task_id]


def test_planner_prefers_deepagents_execution_graph_when_available() -> None:
    bundle = _bundle()
    snapshot = StateTranslatorService(get_settings()).translate(bundle)
    planner = PlannerService(
        get_settings(),
        {"name": "planner"},
        OptimizerTool(DegradationEstimator()),
        azure_openai_client=MockAzureGraphClient(None),
        deepagents_runtime=MockDeepAgentsRuntime(
            {
                "planner_summary": "DeepAgents selected forecast-aware control path",
                "tasks": [
                    {"agent_name": "goal_interpreter", "title": "Frame objective", "rationale": "Align plan", "depends_on": []},
                    {"agent_name": "forecast_auditor", "title": "Validate forecast", "rationale": "Risk gating", "depends_on": []},
                    {"agent_name": "planner", "title": "Compose graph", "rationale": "Need synthesis", "depends_on": ["goal_interpreter", "forecast_auditor"]},
                    {"agent_name": "policy", "title": "Validate dispatch", "rationale": "Guardrails", "depends_on": ["planner"]},
                ],
            }
        ),
    )

    graph = planner.build_execution_graph(
        snapshot,
        ObjectiveContext(
            cost_priority=0.5,
            pv_payback_priority=0.25,
            ess_utilization_priority=0.25,
            strategy_focus="pv_capture",
            external_signals={"pv_uncertainty_ratio": 0.4},
        ),
        ScenarioDefinition(
            scenario_id="pv_surplus_capture",
            name="PV Surplus Capture",
            description="test",
            preferred_agents=["goal_interpreter", "forecast_auditor", "planner", "policy"],
            trigger="pv_surplus",
            strategy_focus="pv_capture",
        ),
        memory_hints=["weather volatility observed"],
        protocol_messages=[],
    )

    assert graph.planner_summary == "DeepAgents selected forecast-aware control path"
    assert [task.agent_name for task in graph.tasks] == ["goal_interpreter", "forecast_auditor", "planner", "policy"]
    assert graph.tasks[2].depends_on == [graph.tasks[0].task_id, graph.tasks[1].task_id]


def test_planner_falls_back_when_llm_graph_is_invalid() -> None:
    bundle = _bundle()
    snapshot = StateTranslatorService(get_settings()).translate(bundle)
    planner = PlannerService(
        get_settings(),
        {"name": "planner"},
        OptimizerTool(DegradationEstimator()),
        azure_openai_client=MockAzureGraphClient(
            {
                "planner_summary": "invalid graph",
                "tasks": [
                    {"agent_name": "executor", "title": "Execute first", "rationale": "bad order", "depends_on": []}
                ],
            }
        ),
    )

    graph = planner.build_execution_graph(
        snapshot,
        ObjectiveContext(
            cost_priority=0.5,
            pv_payback_priority=0.25,
            ess_utilization_priority=0.25,
            strategy_focus="cost_saving",
            external_signals={},
        ),
        _scenario(),
        memory_hints=[],
    )

    assert "fallback" in graph.planner_summary.lower()
    task_by_agent = {task.agent_name: task for task in graph.tasks}
    assert "goal_interpreter" in task_by_agent
    assert "planner" in task_by_agent
    assert "policy" in task_by_agent
    assert task_by_agent["market_agent"].depends_on == []
    assert task_by_agent["goal_interpreter"].depends_on == []
    assert task_by_agent["planner"].depends_on == [task_by_agent["goal_interpreter"].task_id, task_by_agent["market_agent"].task_id]
    assert task_by_agent["critic"].depends_on == [task_by_agent["planner"].task_id, task_by_agent["market_agent"].task_id]
    assert task_by_agent["policy"].depends_on == [task_by_agent["planner"].task_id, task_by_agent["critic"].task_id]
