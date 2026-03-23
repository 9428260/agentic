import time
from datetime import datetime, timezone

from packages.common.workflow import AgentExecutionContext, _execute_graph
from packages.domain.models import AgentTask, DemoRunRequest, ExecutionGraph, ScenarioDefinition, TimelineRun


def test_execute_graph_runs_independent_tasks_in_parallel(monkeypatch) -> None:
    timestamps: dict[str, float] = {}

    def make_handler(agent_name: str, delay: float):
        def handler(context: AgentExecutionContext, task: AgentTask) -> dict:
            timestamps[f"{agent_name}_start"] = time.perf_counter()
            time.sleep(delay)
            timestamps[f"{agent_name}_end"] = time.perf_counter()
            return {"completed": True, "agent_name": agent_name}

        return handler

    monkeypatch.setattr(
        "packages.common.workflow._agent_registry",
        lambda: {
            "root_a": make_handler("root_a", 0.2),
            "root_b": make_handler("root_b", 0.2),
            "join_c": make_handler("join_c", 0.0),
        },
    )

    root_a = AgentTask(agent_name="root_a", title="A", rationale="root")
    root_b = AgentTask(agent_name="root_b", title="B", rationale="root")
    join_c = AgentTask(
        agent_name="join_c",
        title="C",
        rationale="join",
        depends_on=[root_a.task_id, root_b.task_id],
    )
    graph = ExecutionGraph(planner_summary="parallel test", tasks=[root_a, root_b, join_c])
    context = AgentExecutionContext(
        run=TimelineRun(
            site_id="site_001",
            started_at=datetime.now(timezone.utc),
            status="running",
        ),
        payload=DemoRunRequest(),
        scenario=ScenarioDefinition(
            scenario_id="test",
            name="Test",
            description="parallel dag executor test",
            preferred_agents=["root_a", "root_b", "join_c"],
            trigger="test",
            strategy_focus="test",
        ),
        bundle=None,
        snapshot=None,
        objective=None,
        external_signals={},
        memory_hints=[],
    )

    started = time.perf_counter()
    _execute_graph(context, graph)
    elapsed = time.perf_counter() - started

    assert elapsed < 0.35
    assert timestamps["join_c_start"] >= timestamps["root_a_end"]
    assert timestamps["join_c_start"] >= timestamps["root_b_end"]
    assert set(context.task_outputs) == {"root_a", "root_b", "join_c"}
