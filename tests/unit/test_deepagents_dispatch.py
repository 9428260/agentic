from datetime import datetime, timezone
from types import SimpleNamespace

from packages.common.workflow import AgentExecutionContext, _run_market_agent, _run_policy_agent, _select_execution_wave
from packages.domain.models import AgentTask, DecisionPolicyResult, DemoRunRequest, ScenarioDefinition, TimelineRun


class MockDeepAgentsRuntime:
    def recommend_execution_wave(self, snapshot, objective, scenario, ready_tasks, protocol_messages=None):
        return {
            "wave_summary": "Run market sensing first",
            "selected_agents": ["market_agent"],
            "deferred_agents": ["forecast_auditor"],
            "agent_profiles": {
                "market_agent": {"dispatch_bias": "dr_priority"},
            },
        }


class MockRepository:
    def __init__(self) -> None:
        self.policy_result = None

    def save_protocol_message(self, message) -> None:
        return None

    def save_timeline_run(self, run) -> None:
        return None

    def get_decision(self, decision_id):
        return SimpleNamespace(decision_id=decision_id, site_id="site_001")

    def get_site_bundle(self, site_id):
        return SimpleNamespace(site=SimpleNamespace(site_id=site_id))

    def save_policy_result(self, decision_id, policy) -> None:
        self.policy_result = policy


class MockSemanticRecallService:
    def index_protocol_message(self, message, site_id=None) -> None:
        return None


def test_deepagents_runtime_can_direct_execution_wave(monkeypatch) -> None:
    run = TimelineRun(
        site_id="site_001",
        started_at=datetime.now(timezone.utc),
        status="running",
    )
    context = AgentExecutionContext(
        run=run,
        payload=DemoRunRequest(),
        scenario=ScenarioDefinition(
            scenario_id="test",
            name="Test",
            description="test",
            preferred_agents=["market_agent", "forecast_auditor"],
            trigger="test",
            strategy_focus="dr_reserve",
        ),
        bundle=None,
        snapshot=SimpleNamespace(site_id="site_001"),
        objective=SimpleNamespace(strategy_focus="dr_reserve", urgency_level="high", external_signals={}),
        external_signals={"dr_active": True, "reward_krw_per_kwh": 180.0, "required_reduction_kw": 25.0},
        memory_hints=[],
    )
    ready_tasks = [
        AgentTask(agent_name="market_agent", title="Market", rationale="market first"),
        AgentTask(agent_name="forecast_auditor", title="Forecast", rationale="can wait"),
    ]
    monkeypatch.setattr(
        "packages.common.workflow.get_container",
        lambda: SimpleNamespace(
            planner=SimpleNamespace(deepagents_runtime=MockDeepAgentsRuntime()),
            repository=MockRepository(),
            semantic_recall_service=MockSemanticRecallService(),
        ),
    )

    selected = _select_execution_wave(context, ready_tasks)

    assert [task.agent_name for task in selected] == ["market_agent"]
    assert context.agent_action_profiles["market_agent"]["dispatch_bias"] == "dr_priority"
    assert any(message.from_agent == "deepagents_runtime" for message in run.protocol_messages)
    assert any(event.stage == "deepagents_dispatch" for event in run.events)
    result = _run_market_agent(context, selected[0])
    assert result["profile"]["dispatch_bias"] == "dr_priority"
    assert any(event.metadata.get("dispatch_bias") == "dr_priority" for event in run.events if event.stage == "market_agent")


def test_policy_agent_can_follow_deepagents_tool_choice(monkeypatch) -> None:
    repository = MockRepository()
    run = TimelineRun(
        site_id="site_001",
        started_at=datetime.now(timezone.utc),
        status="running",
    )
    context = AgentExecutionContext(
        run=run,
        payload=DemoRunRequest(),
        scenario=ScenarioDefinition(
            scenario_id="test",
            name="Test",
            description="test",
            preferred_agents=["policy"],
            trigger="test",
            strategy_focus="cost_saving",
        ),
        bundle=None,
        snapshot=SimpleNamespace(site_id="site_001"),
        objective=SimpleNamespace(strategy_focus="cost_saving", urgency_level="medium", external_signals={}),
        external_signals={},
        memory_hints=[],
        task_outputs={"planner": {"decision": {"decision_id": "dec_001", "recommended_plan_id": "plan_001"}}},
        agent_action_profiles={"policy": {"tool_choice": "policy_only", "approval_posture": "strict"}},
    )
    monkeypatch.setattr(
        "packages.common.workflow.run_policy_and_execution",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("preview path should not run")),
    )
    monkeypatch.setattr(
        "packages.common.workflow.get_container",
        lambda: SimpleNamespace(
            planner=SimpleNamespace(deepagents_runtime=None),
            repository=repository,
            semantic_recall_service=MockSemanticRecallService(),
            policy_engine=SimpleNamespace(
                evaluate=lambda decision, bundle: DecisionPolicyResult(
                    decision_id=decision.decision_id,
                    status="approved_with_warning",
                    warnings=["manual policy path"],
                    requires_human_approval=True,
                )
            ),
        ),
    )

    result = _run_policy_agent(context, AgentTask(agent_name="policy", title="Policy", rationale="policy"))

    assert result["tool_choice"] == "policy_only"
    assert result["policy_and_execution"]["execution"] is None
    assert repository.policy_result is not None
    assert any(event.metadata.get("tool_choice") == "policy_only" for event in run.events if event.stage == "policy")
