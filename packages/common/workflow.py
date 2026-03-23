from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from threading import RLock, Thread

from packages.common.bootstrap import get_container
from packages.common.config import get_settings
from packages.domain.models import (
    ActionExecutionRequest,
    AgentTask,
    AgentProtocolMessage,
    DashboardSummary,
    DemoRunResponse,
    DemoRunRequest,
    ExecutionGraph,
    EvaluationCreateRequest,
    IncidentRecord,
    KPIResponse,
    PlanRequest,
    ReplanRequest,
    ScenarioDefinition,
    SiteIngestRequest,
    TimelineEvent,
    TimelineRun,
)


SCENARIOS: dict[str, ScenarioDefinition] = {
    "tou_optimization": ScenarioDefinition(
        scenario_id="tou_optimization",
        name="TOU Optimization",
        description="요금 시간대 차익과 피크 저감을 우선하는 기본 시나리오",
        preferred_agents=["goal_interpreter", "planner", "optimizer", "critic", "policy", "executor", "evaluator", "memory"],
        trigger="tou_schedule",
        strategy_focus="cost_saving",
    ),
    "pv_surplus_capture": ScenarioDefinition(
        scenario_id="pv_surplus_capture",
        name="PV Surplus Capture",
        description="PV 잉여 흡수와 자가소비 극대화를 우선하는 시나리오",
        preferred_agents=["goal_interpreter", "forecast_auditor", "planner", "optimizer", "critic", "policy", "executor", "evaluator", "memory"],
        trigger="pv_surplus",
        strategy_focus="pv_capture",
    ),
    "dr_event_response": ScenarioDefinition(
        scenario_id="dr_event_response",
        name="DR Event Response",
        description="DR 대응과 방전 여력 확보를 우선하는 시나리오",
        preferred_agents=["goal_interpreter", "market_agent", "planner", "critic", "policy", "human_interface", "executor", "evaluator", "memory"],
        trigger="dr_event",
        strategy_focus="dr_reserve",
    ),
    "data_degradation_safe_mode": ScenarioDefinition(
        scenario_id="data_degradation_safe_mode",
        name="Data Degradation Safe Mode",
        description="센서 품질 저하 시 안전 모드와 승인 중심 운영 시나리오",
        preferred_agents=["goal_interpreter", "forecast_auditor", "critic", "policy", "human_interface"],
        trigger="sensor_quality_drop",
        strategy_focus="safe_mode",
    ),
}


@dataclass
class AgentExecutionContext:
    run: TimelineRun
    payload: DemoRunRequest
    scenario: ScenarioDefinition
    bundle: SiteIngestRequest
    snapshot: object
    objective: object
    external_signals: dict
    memory_hints: list[str]
    task_outputs: dict[str, dict] = field(default_factory=dict)
    agent_action_profiles: dict[str, dict] = field(default_factory=dict)
    lock: RLock = field(default_factory=RLock)


def _completed_task_ids(execution_graph: ExecutionGraph) -> set[str]:
    return {task.task_id for task in execution_graph.tasks if task.status in {"completed", "skipped"}}


def ingest_sample(path: str | Path) -> SiteIngestRequest:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    bundle = SiteIngestRequest.model_validate(payload)
    container = get_container()
    container.repository.save_site_bundle(bundle)
    return bundle


def run_planning(site_id: str) -> dict:
    container = get_container()
    bundle = container.repository.get_site_bundle(site_id)
    if bundle is None:
        raise ValueError(f"site bundle not found: {site_id}")
    snapshot = container.state_translator.translate(bundle)
    external_signals = gather_external_signals(site_id)
    objective = container.goal_interpreter.interpret(
        snapshot,
        PlanRequest(site_id=site_id, snapshot_time=snapshot.snapshot_time, objective_weights=bundle.objective_weights),
        external_signals=external_signals,
    )
    memory_hints = container.memory_service.retrieve(snapshot)
    decision = container.planner.create_plan(snapshot, objective, bundle, memory_hints)
    decision.recommended_plan_id = container.critic.choose_recommended_plan(decision)
    container.repository.save_decision(decision)
    return decision.model_dump(mode="json")


def run_policy_and_execution(decision_id: str, force_execute: bool = False) -> dict:
    container = get_container()
    decision = container.repository.get_decision(decision_id)
    if decision is None:
        raise ValueError(f"decision not found: {decision_id}")
    bundle = container.repository.get_site_bundle(decision.site_id)
    if bundle is None:
        raise ValueError(f"site bundle not found: {decision.site_id}")
    policy = container.policy_engine.evaluate(decision, bundle)
    container.repository.save_policy_result(decision_id, policy)
    if policy.status == "rejected":
        incident = IncidentRecord(
            incident_type="policy_violation",
            severity="high",
            site_id=decision.site_id,
            message="decision rejected by policy engine",
            created_at=decision.candidate_plans[0].actions[0].start_time,
            context={"decision_id": decision_id, "violation_count": len(policy.violations)},
        )
        container.repository.save_incident(incident)
        container.semantic_recall_service.index_incident(incident)
        return {"policy": policy.model_dump(mode="json"), "execution": None}
    plan = next(plan for plan in decision.candidate_plans if plan.plan_id == decision.recommended_plan_id)
    execution = container.executor.execute(
        decision,
        ActionExecutionRequest(decision_id=decision_id, actions=plan.actions, force_execute=force_execute).actions,
        bundle,
    )
    if policy.requires_human_approval and not force_execute:
        return {"policy": policy.model_dump(mode="json"), "execution": {"status": "pending_approval", "executions": []}}
    container.repository.save_execution(decision_id, execution)
    return {"policy": policy.model_dump(mode="json"), "execution": execution.model_dump(mode="json")}


def run_evaluation(decision_id: str) -> dict:
    container = get_container()
    _ = EvaluationCreateRequest(decision_id=decision_id)
    decision = container.repository.get_decision(decision_id)
    execution = container.repository.get_execution(decision_id)
    if decision is None or execution is None:
        raise ValueError(f"evaluation prerequisites missing for {decision_id}")
    record = container.evaluator.evaluate(decision, execution)
    container.repository.save_evaluation(record)
    strategy = next(
        (plan.strategy for plan in decision.candidate_plans if plan.plan_id == decision.recommended_plan_id),
        None,
    )
    container.semantic_recall_service.index_evaluation(record, decision.site_id, strategy=strategy)
    return record.model_dump(mode="json")


def run_replan(site_id: str, trigger: str, severity: str = "medium", force_execute: bool = False) -> dict:
    container = get_container()
    bundle = container.repository.get_site_bundle(site_id)
    if bundle is None:
        raise ValueError(f"site bundle not found: {site_id}")
    latest = max(bundle.telemetry, key=lambda item: item.timestamp)
    request = ReplanRequest(site_id=site_id, trigger=trigger, severity=severity, trigger_time=latest.timestamp)
    container.repository.save_replan_event(request.model_dump(mode="json"))
    container.cache_store.append_replan_event(site_id, request.model_dump(mode="json"))
    snapshot = container.state_translator.translate(bundle)
    objective = container.goal_interpreter.interpret_for_replan(
        snapshot,
        request,
        external_signals=gather_external_signals(site_id),
    )
    memory_hints = container.memory_service.retrieve(snapshot)
    decision = container.planner.create_plan(snapshot, objective, bundle, memory_hints, trigger=trigger)
    decision.recommended_plan_id = container.critic.choose_recommended_plan(decision)
    container.repository.save_decision(decision)
    result = run_policy_and_execution(decision.decision_id, force_execute=force_execute)
    return {"decision": decision.model_dump(mode="json"), **result}


def dashboard_payload() -> dict:
    container = get_container()
    settings = get_settings()
    summary = container.evaluator.dashboard_summary(
        autonomy_mode=settings.autonomy_mode,
        evaluations=container.repository.list_evaluations(),
        pending_approvals=container.repository.pending_approval_count(),
        incidents=container.repository.list_incidents(),
        replan_count=container.cache_store.replan_count() or len(container.repository.replan_events),
        last_decision_id=container.repository.last_decision_id(),
    )
    return summary.model_dump(mode="json")


def run_demo_flow(payload: DemoRunRequest) -> DemoRunResponse:
    run = create_demo_run(payload.site_id, payload.sample_path)
    scenario = get_scenario_definition(payload.scenario_id)
    run.scenario_id = scenario.scenario_id
    run.scenario_name = scenario.name
    run.active_agents = scenario.preferred_agents
    get_container().repository.save_timeline_run(run)
    execute_demo_run(run.run_id, payload)
    container = get_container()
    summary = DashboardSummary.model_validate(dashboard_payload())
    kpi = KPIResponse.model_validate(container.evaluator.summary(container.repository.list_evaluations()).model_dump())
    latest = container.repository.latest_timeline_run()
    if latest is None:
        raise ValueError("timeline run not found after demo execution")
    return DemoRunResponse(run=latest, summary=summary, kpi=kpi)


def create_demo_run(site_id: str, sample_path: str) -> TimelineRun:
    container = get_container()
    scenario = get_scenario_definition("tou_optimization")
    run = TimelineRun(
        site_id=site_id,
        scenario_id=scenario.scenario_id,
        scenario_name=scenario.name,
        active_agents=scenario.preferred_agents,
        started_at=datetime.now(timezone.utc),
        status="running",
        events=[],
    )
    _append_timeline_event(
        run,
        stage="ingest",
        status="running",
        title="데모 실행 시작",
        detail=f"{sample_path} 샘플 데이터를 불러오는 중입니다",
    )
    container.repository.save_timeline_run(run)
    return run


def start_demo_run_async(payload: DemoRunRequest) -> TimelineRun:
    run = create_demo_run(payload.site_id, payload.sample_path)
    scenario = get_scenario_definition(payload.scenario_id)
    run.scenario_id = scenario.scenario_id
    run.scenario_name = scenario.name
    run.active_agents = scenario.preferred_agents
    get_container().repository.save_timeline_run(run)
    thread = Thread(target=execute_demo_run, args=(run.run_id, payload), daemon=True)
    thread.start()
    return run


def execute_demo_run(run_id: str, payload: DemoRunRequest) -> None:
    container = get_container()
    run = container.repository.latest_timeline_run()
    if run is None or run.run_id != run_id:
        run = _get_timeline_run(run_id)
    scenario = get_scenario_definition(payload.scenario_id)
    try:
        _record_timeline_event(run, stage="scenario", status="completed", title="시나리오 활성화", detail=scenario.description, metadata={"agent": "scenario_router", "scenario_id": scenario.scenario_id})
        ingest_sample(payload.sample_path)
        _record_timeline_event(run, stage="ingest", status="completed", title="상태 데이터 적재 완료", detail=f"{payload.site_id} 사이트의 샘플 데이터를 적재했습니다", metadata={"agent": "ingestion_service"})

        bundle = container.repository.get_site_bundle(payload.site_id)
        if bundle is None:
            raise ValueError(f"site bundle not found: {payload.site_id}")
        snapshot = container.state_translator.translate(bundle)
        run.semantic_recall = container.semantic_recall_service.recall_hits_for_snapshot(snapshot, limit=5)
        container.repository.save_timeline_run(run)
        _record_timeline_event(
            run,
            stage="translate",
            status="completed",
            title="상태 해석 완료",
            detail=f"순부하 {snapshot.derived_state.net_load_kw:.1f} kW, 데이터 품질 {snapshot.derived_state.data_quality}",
            metadata={"confidence_score": snapshot.derived_state.confidence_score, "agent": "state_translator"},
        )
        external_signals = gather_external_signals(payload.site_id)
        objective = container.goal_interpreter.interpret(
            snapshot,
            PlanRequest(site_id=payload.site_id, snapshot_time=snapshot.snapshot_time, objective_weights=bundle.objective_weights),
            external_signals=external_signals,
        )
        _record_protocol_message(
            run,
            from_agent="goal_interpreter",
            to_agent="planner",
            message_type="objective_context",
            summary="Goal interpreter delivered objective context to planner",
            payload={"strategy_focus": objective.strategy_focus, "urgency_level": objective.urgency_level},
        )
        memory_hints = container.memory_service.retrieve(snapshot)
        execution_graph = container.planner.build_execution_graph(
            snapshot,
            objective,
            scenario,
            memory_hints,
            protocol_messages=list(run.protocol_messages),
        )
        run.execution_graph = execution_graph
        run.active_agents = [task.agent_name for task in execution_graph.tasks]
        container.repository.save_timeline_run(run)
        _record_timeline_event(
            run,
            stage="planner_graph",
            status="completed",
            title="플래너 실행 그래프 생성 완료",
            detail=execution_graph.planner_summary,
            metadata={"agent": "planner", "task_count": len(execution_graph.tasks)},
        )
        context = AgentExecutionContext(
            run=run,
            payload=payload,
            scenario=scenario,
            bundle=bundle,
            snapshot=snapshot,
            objective=objective,
            external_signals=external_signals,
            memory_hints=memory_hints,
        )
        _execute_graph(context, execution_graph)

        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        container.repository.save_timeline_run(run)
    except Exception as exc:
        run.status = "failed"
        run.completed_at = datetime.now(timezone.utc)
        _record_timeline_event(
            run,
            stage="error",
            status="rejected",
            title="데모 실행 실패",
            detail=str(exc),
        )
        container.repository.save_timeline_run(run)
        return


def latest_timeline_payload() -> TimelineRun | None:
    return get_container().repository.latest_timeline_run()


def timeline_by_run_id(run_id: str) -> TimelineRun | None:
    run = _get_timeline_run(run_id, raise_if_missing=False)
    return run


def list_scenarios() -> list[ScenarioDefinition]:
    return list(SCENARIOS.values())


def get_scenario_definition(scenario_id: str) -> ScenarioDefinition:
    return SCENARIOS.get(scenario_id, SCENARIOS["tou_optimization"])


def _append_timeline_event(
    run: TimelineRun,
    stage: str,
    status: str,
    title: str,
    detail: str,
    metadata: dict | None = None,
) -> None:
    run.events.append(
        TimelineEvent(
            event_time=datetime.now(timezone.utc),
            stage=stage,
            status=status,
            title=title,
            detail=detail,
            metadata=metadata or {},
        )
    )


def _record_timeline_event(
    run: TimelineRun,
    stage: str,
    status: str,
    title: str,
    detail: str,
    metadata: dict | None = None,
    lock: RLock | None = None,
) -> None:
    if lock is None:
        _append_timeline_event(run, stage, status, title, detail, metadata)
        get_container().repository.save_timeline_run(run)
        return
    with lock:
        _append_timeline_event(run, stage, status, title, detail, metadata)
        get_container().repository.save_timeline_run(run)


def _record_protocol_message(
    run: TimelineRun,
    from_agent: str,
    to_agent: str,
    message_type: str,
    summary: str,
    payload: dict[str, str | float | int | bool | None] | None = None,
    lock: RLock | None = None,
) -> None:
    if lock is None:
        lock = RLock()
    with lock:
        message = AgentProtocolMessage(
            created_at=datetime.now(timezone.utc),
            run_id=run.run_id,
            decision_id=run.decision_id,
            from_agent=from_agent,
            to_agent=to_agent,
            message_type=message_type,
            summary=summary,
            payload=payload or {},
        )
        run.protocol_messages.append(message)
        repository = get_container().repository
        repository.save_protocol_message(message)
        get_container().semantic_recall_service.index_protocol_message(message, site_id=run.site_id)
        repository.save_timeline_run(run)


def _execute_graph(context: AgentExecutionContext, execution_graph: ExecutionGraph) -> None:
    registry = _agent_registry()
    pending = {task.task_id: task for task in execution_graph.tasks}
    running: dict[Future, AgentTask] = {}
    max_workers = max(1, min(4, len(execution_graph.tasks)))

    with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="dag-exec") as executor:
        while pending or running:
            completed_ids = _completed_task_ids(execution_graph)
            ready_tasks = [
                task
                for task in pending.values()
                if all(dep in completed_ids for dep in task.depends_on)
            ]
            ready_tasks = _select_execution_wave(context, ready_tasks)
            for task in ready_tasks:
                handler = registry.get(task.agent_name)
                if handler is None:
                    task.status = "skipped"
                    del pending[task.task_id]
                    continue
                future = executor.submit(handler, context, task)
                running[future] = task
                del pending[task.task_id]
            if not running:
                if pending:
                    raise ValueError("execution graph has unresolved dependencies")
                break
            done, _ = wait(running.keys(), return_when=FIRST_COMPLETED)
            for future in done:
                task = running.pop(future)
                result = future.result()
                task.status = "completed" if result.get("completed", True) else "skipped"
                with context.lock:
                    context.task_outputs[task.agent_name] = result


def _select_execution_wave(context: AgentExecutionContext, ready_tasks: list[AgentTask]) -> list[AgentTask]:
    if len(ready_tasks) <= 1:
        return ready_tasks
    container = get_container()
    deepagents_runtime = getattr(container.planner, "deepagents_runtime", None)
    if deepagents_runtime is None:
        return ready_tasks
    recommendation = deepagents_runtime.recommend_execution_wave(
        context.snapshot,
        context.objective,
        context.scenario,
        ready_tasks,
        protocol_messages=list(context.run.protocol_messages),
    )
    if not isinstance(recommendation, dict):
        return ready_tasks
    selected_agents = recommendation.get("selected_agents")
    agent_profiles = recommendation.get("agent_profiles")
    wave_summary = recommendation.get("wave_summary")
    if not isinstance(selected_agents, list) or not selected_agents:
        return ready_tasks
    selected_agent_names = [agent_name for agent_name in selected_agents if isinstance(agent_name, str)]
    selected = [task for task in ready_tasks if task.agent_name in selected_agent_names]
    if not selected:
        return ready_tasks
    normalized_profiles: dict[str, dict] = {}
    if isinstance(agent_profiles, dict):
        for agent_name, profile in agent_profiles.items():
            if isinstance(agent_name, str) and isinstance(profile, dict):
                normalized_profiles[agent_name] = profile
    with context.lock:
        context.agent_action_profiles.update(normalized_profiles)
    _record_protocol_message(
        context.run,
        from_agent="deepagents_runtime",
        to_agent="dag_executor",
        message_type="execution_wave_selection",
        summary=str(wave_summary or "DeepAgents selected the next execution wave"),
        payload={
            "selected_agents": ",".join(task.agent_name for task in selected),
            "profiled_agents": ",".join(sorted(normalized_profiles)),
            "ready_count": len(ready_tasks),
        },
        lock=context.lock,
    )
    _record_timeline_event(
        context.run,
        stage="deepagents_dispatch",
        status="completed",
        title="DeepAgents 실행 wave 선택 완료",
        detail=str(wave_summary or f"실행 가능 agent {len(ready_tasks)}개 중 {len(selected)}개를 선택했습니다"),
        metadata={
            "agent": "deepagents_runtime",
            "selected_agents": ", ".join(task.agent_name for task in selected),
        },
        lock=context.lock,
    )
    return selected


def _agent_action_profile(context: AgentExecutionContext, agent_name: str) -> dict:
    with context.lock:
        profile = context.agent_action_profiles.get(agent_name, {})
    return profile if isinstance(profile, dict) else {}


def _agent_tool_choice(
    context: AgentExecutionContext,
    agent_name: str,
    allowed_tools: set[str],
    default_tool: str,
) -> str:
    profile = _agent_action_profile(context, agent_name)
    tool_name = profile.get("tool_choice")
    if isinstance(tool_name, str) and tool_name in allowed_tools:
        return tool_name
    return default_tool


def _agent_registry() -> dict[str, callable]:
    return {
        "goal_interpreter": _run_goal_interpreter_agent,
        "forecast_auditor": _run_forecast_auditor,
        "market_agent": _run_market_agent,
        "planner": _run_planner_agent,
        "optimizer": _run_optimizer_agent,
        "critic": _run_critic_agent,
        "policy": _run_policy_agent,
        "human_interface": _run_human_interface_agent,
        "executor": _run_executor_agent,
        "evaluator": _run_evaluator_agent,
        "memory": _run_memory_agent,
    }


def _latest_protocol_message(
    run: TimelineRun,
    *,
    to_agent: str | None = None,
    from_agent: str | None = None,
    message_type: str | None = None,
    lock: RLock | None = None,
) -> AgentProtocolMessage | None:
    if lock is None:
        messages = list(run.protocol_messages)
    else:
        with lock:
            messages = list(run.protocol_messages)
    for message in reversed(messages):
        if to_agent is not None and message.to_agent != to_agent:
            continue
        if from_agent is not None and message.from_agent != from_agent:
            continue
        if message_type is not None and message.message_type != message_type:
            continue
        return message
    return None


def _protocol_payload(
    run: TimelineRun,
    *,
    to_agent: str | None = None,
    from_agent: str | None = None,
    message_type: str | None = None,
    lock: RLock | None = None,
) -> dict:
    message = _latest_protocol_message(
        run,
        to_agent=to_agent,
        from_agent=from_agent,
        message_type=message_type,
        lock=lock,
    )
    return {} if message is None else dict(message.payload)


def _run_goal_interpreter_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    profile = _agent_action_profile(context, task.agent_name)
    framing_style = str(profile.get("framing_style", "standard"))
    _record_timeline_event(
        context.run,
        stage="goal_interpreter",
        status="completed",
        title=task.title,
        detail=f"전략 초점 {context.objective.strategy_focus}, 긴급도 {context.objective.urgency_level}, 프레이밍 {framing_style}",
        metadata={"agent": task.agent_name, "framing_style": framing_style},
        lock=context.lock,
    )
    return {"completed": True, "profile": profile}


def _run_forecast_auditor(context: AgentExecutionContext, task: AgentTask) -> dict:
    profile = _agent_action_profile(context, task.agent_name)
    audit_depth = str(profile.get("audit_depth", "standard"))
    payload = {
        "pv_uncertainty_ratio": context.external_signals["pv_uncertainty_ratio"],
        "cloud_cover_risk": context.external_signals["cloud_cover_risk"],
        "audit_depth": audit_depth,
    }
    _record_protocol_message(
        context.run,
        from_agent="forecast_auditor",
        to_agent="planner",
        message_type="forecast_risk_assessment",
        summary="Forecast auditor supplied PV uncertainty and cloud risk assessment",
        payload=payload,
        lock=context.lock,
    )
    _record_timeline_event(
        context.run,
        stage=task.agent_name,
        status="completed",
        title=task.title,
        detail=f"PV 불확실성 {payload['pv_uncertainty_ratio']}, 구름 리스크 {payload['cloud_cover_risk']}, 점검 강도 {audit_depth}",
        metadata={"agent": task.agent_name, "audit_depth": audit_depth},
        lock=context.lock,
    )
    return {"completed": True, "forecast_assessment": payload}


def _run_market_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    profile = _agent_action_profile(context, task.agent_name)
    dispatch_bias = str(profile.get("dispatch_bias", "balanced"))
    payload = {
        "dr_active": context.external_signals["dr_active"],
        "reward_krw_per_kwh": context.external_signals["reward_krw_per_kwh"],
        "required_reduction_kw": context.external_signals["required_reduction_kw"],
        "dispatch_bias": dispatch_bias,
    }
    _record_protocol_message(
        context.run,
        from_agent="market_agent",
        to_agent="planner",
        message_type="market_signal_assessment",
        summary="Market agent delivered DR event value and reduction target",
        payload=payload,
        lock=context.lock,
    )
    _record_timeline_event(
        context.run,
        stage=task.agent_name,
        status="completed",
        title=task.title,
        detail=f"DR 활성 {payload['dr_active']}, 보상 {payload['reward_krw_per_kwh']}, 실행 편향 {dispatch_bias}",
        metadata={"agent": task.agent_name, "dispatch_bias": dispatch_bias},
        lock=context.lock,
    )
    return {"completed": True, "market_assessment": payload, "profile": profile}


def _run_planner_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    container = get_container()
    profile = _agent_action_profile(context, task.agent_name)
    tool_choice = _agent_tool_choice(
        context,
        task.agent_name,
        {"planner_service", "safe_mode_planner"},
        "planner_service",
    )
    objective_payload = _protocol_payload(
        context.run,
        to_agent="planner",
        from_agent="goal_interpreter",
        message_type="objective_context",
        lock=context.lock,
    )
    forecast_payload = _protocol_payload(
        context.run,
        to_agent="planner",
        from_agent="forecast_auditor",
        message_type="forecast_risk_assessment",
        lock=context.lock,
    )
    market_payload = _protocol_payload(
        context.run,
        to_agent="planner",
        from_agent="market_agent",
        message_type="market_signal_assessment",
        lock=context.lock,
    )
    _record_protocol_message(
        context.run,
        from_agent="planner",
        to_agent="optimizer",
        message_type="candidate_generation_request",
        summary="Planner requested optimized candidate plans",
        payload={
            "strategy_focus": str(objective_payload.get("strategy_focus", context.objective.strategy_focus)),
            "pv_uncertainty_ratio": float(forecast_payload.get("pv_uncertainty_ratio", context.external_signals.get("pv_uncertainty_ratio", 0.0)) or 0.0),
            "dr_active": bool(market_payload.get("dr_active", context.external_signals.get("dr_active", False))),
            "planning_style": str(profile.get("planning_style", "balanced")),
            "tool_choice": tool_choice,
        },
        lock=context.lock,
    )
    planning_objective = context.objective
    if tool_choice == "safe_mode_planner":
        planning_objective = context.objective.model_copy(update={"strategy_focus": "safe_mode"})
    decision_obj = container.planner.create_plan(context.snapshot, planning_objective, context.bundle, context.memory_hints)
    decision_obj.recommended_plan_id = container.critic.choose_recommended_plan(decision_obj)
    container.repository.save_decision(decision_obj)
    decision = decision_obj.model_dump(mode="json")
    context.run.decision_id = decision["decision_id"]
    _record_protocol_message(
        context.run,
        from_agent="optimizer",
        to_agent="critic",
        message_type="candidate_plan_bundle",
        summary="Optimizer delivered candidate plans to critic",
        payload={"decision_id": decision["decision_id"], "candidate_count": len(decision["candidate_plans"])},
        lock=context.lock,
    )
    _record_timeline_event(
        context.run,
        stage="plan",
        status="completed",
        title=task.title,
        detail=str(decision["summary"]),
        metadata={
            "decision_id": decision["decision_id"],
            "candidate_count": len(decision["candidate_plans"]),
            "recommended_plan_id": decision["recommended_plan_id"],
            "agent": task.agent_name,
            "planning_style": str(profile.get("planning_style", "balanced")),
            "tool_choice": tool_choice,
        },
        lock=context.lock,
    )
    return {"completed": True, "decision": decision, "profile": profile, "tool_choice": tool_choice}


def _run_optimizer_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    decision = context.task_outputs.get("planner", {}).get("decision")
    optimizer_request = _protocol_payload(
        context.run,
        to_agent="optimizer",
        from_agent="planner",
        message_type="candidate_generation_request",
        lock=context.lock,
    )
    profile = _agent_action_profile(context, task.agent_name)
    _record_timeline_event(
        context.run,
        stage="optimizer",
        status="completed",
        title=task.title,
        detail="플래너 후보안 생성 과정에서 최적화 계산을 수행했습니다",
        metadata={
            "agent": task.agent_name,
            "decision_id": None if decision is None else decision.get("decision_id"),
            "strategy_focus": optimizer_request.get("strategy_focus"),
            "optimization_mode": str(profile.get("optimization_mode", "default")),
        },
        lock=context.lock,
    )
    return {"completed": True, "optimizer_request": optimizer_request, "profile": profile}


def _run_critic_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    container = get_container()
    profile = _agent_action_profile(context, task.agent_name)
    tool_choice = _agent_tool_choice(
        context,
        task.agent_name,
        {"critic_service", "heuristic_critic"},
        "critic_service",
    )
    candidate_bundle = _protocol_payload(
        context.run,
        to_agent="critic",
        from_agent="optimizer",
        message_type="candidate_plan_bundle",
        lock=context.lock,
    )
    decision_id = candidate_bundle.get("decision_id")
    decision = None
    if isinstance(decision_id, str) and decision_id:
        decision = container.repository.get_decision(decision_id)
    if decision is None:
        planner_output = context.task_outputs.get("planner", {}).get("decision")
        if planner_output is not None:
            decision_id = planner_output["decision_id"]
            decision = container.repository.get_decision(decision_id)
    if decision is None:
        return {"completed": False}
    if tool_choice == "heuristic_critic":
        critic = type(container.critic)(azure_openai_client=None).review(decision)
    else:
        critic = container.critic.review(decision)
    _record_protocol_message(
        context.run,
        from_agent="critic",
        to_agent="planner",
        message_type="plan_review",
        summary="Critic returned weaknesses and safer alternatives",
        payload={
            "decision_id": decision.decision_id,
            "recommended_plan_id": critic.recommended_plan_id or "",
            "tool_choice": tool_choice,
        },
        lock=context.lock,
    )
    _record_timeline_event(
        context.run,
        stage="critic",
        status="completed",
        title=task.title,
        detail=critic.summary,
        metadata={
            "recommended_plan_id": critic.recommended_plan_id,
            "agent": task.agent_name,
            "scrutiny_level": str(profile.get("scrutiny_level", "standard")),
            "tool_choice": tool_choice,
        },
        lock=context.lock,
    )
    return {"completed": True, "critic": critic.model_dump(mode="json"), "profile": profile, "tool_choice": tool_choice}


def _run_policy_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    container = get_container()
    profile = _agent_action_profile(context, task.agent_name)
    tool_choice = _agent_tool_choice(
        context,
        task.agent_name,
        {"policy_only", "policy_with_preview"},
        "policy_with_preview",
    )
    planner_decision = context.task_outputs.get("planner", {}).get("decision")
    critic_review = _protocol_payload(
        context.run,
        to_agent="planner",
        from_agent="critic",
        message_type="plan_review",
        lock=context.lock,
    )
    if planner_decision is None:
        return {"completed": False}
    decision_id = str(critic_review.get("decision_id") or planner_decision["decision_id"])
    recommended_plan_id = str(critic_review.get("recommended_plan_id") or planner_decision["recommended_plan_id"])
    _record_protocol_message(
        context.run,
        from_agent="planner",
        to_agent="policy",
        message_type="approval_request",
        summary="Planner submitted final plan to policy agent",
        payload={"decision_id": decision_id, "recommended_plan_id": recommended_plan_id, "tool_choice": tool_choice},
        lock=context.lock,
    )
    if tool_choice == "policy_only":
        decision_obj = container.repository.get_decision(decision_id)
        bundle = None if decision_obj is None else container.repository.get_site_bundle(decision_obj.site_id)
        if decision_obj is None or bundle is None:
            return {"completed": False}
        policy = container.policy_engine.evaluate(decision_obj, bundle)
        container.repository.save_policy_result(decision_id, policy)
        policy_and_execution = {"policy": policy.model_dump(mode="json"), "execution": None}
    else:
        policy_and_execution = run_policy_and_execution(decision_id, force_execute=False)
    policy = policy_and_execution["policy"]
    if policy["status"] != "rejected":
        _record_protocol_message(
            context.run,
            from_agent="policy",
            to_agent="executor",
            message_type="approved_action_handoff",
            summary="Policy agent forwarded executable plan",
            payload={"decision_id": decision_id, "requires_human_approval": policy["requires_human_approval"]},
            lock=context.lock,
        )
    if policy["requires_human_approval"]:
        _record_protocol_message(
            context.run,
            from_agent="policy",
            to_agent="human_interface",
            message_type="approval_brief_request",
            summary="Policy agent requested operator-facing approval brief",
            payload={"decision_id": decision_id, "status": policy["status"]},
            lock=context.lock,
        )
    _record_timeline_event(
        context.run,
        stage="policy",
        status="warning" if policy["status"] != "approved" else "completed",
        title=task.title,
        detail=f"정책 판단 결과 {policy['status']}",
        metadata={
            "requires_human_approval": policy["requires_human_approval"],
            "agent": task.agent_name,
            "approval_posture": str(profile.get("approval_posture", "standard")),
            "tool_choice": tool_choice,
        },
        lock=context.lock,
    )
    return {"completed": True, "policy_and_execution": policy_and_execution, "profile": profile, "tool_choice": tool_choice}


def _run_human_interface_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    profile = _agent_action_profile(context, task.agent_name)
    approval_brief = _protocol_payload(
        context.run,
        to_agent="human_interface",
        from_agent="policy",
        message_type="approval_brief_request",
        lock=context.lock,
    )
    policy_and_execution = context.task_outputs.get("policy", {}).get("policy_and_execution")
    policy_requires = bool(approval_brief.get("decision_id"))
    if not policy_requires and policy_and_execution is not None:
        policy_requires = policy_and_execution["policy"]["requires_human_approval"]
    _record_timeline_event(
        context.run,
        stage="human_interface",
        status="warning" if policy_requires else "completed",
        title=task.title,
        detail="운영자 승인 판단을 위한 요약을 생성했습니다",
        metadata={"agent": task.agent_name, "brief_style": str(profile.get("brief_style", "standard"))},
        lock=context.lock,
    )
    return {"completed": True, "profile": profile}


def _run_executor_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    profile = _agent_action_profile(context, task.agent_name)
    handoff_payload = _protocol_payload(
        context.run,
        to_agent="executor",
        from_agent="policy",
        message_type="approved_action_handoff",
        lock=context.lock,
    )
    decision_id = handoff_payload.get("decision_id")
    if not isinstance(decision_id, str) or not decision_id:
        planner_decision = context.task_outputs.get("planner", {}).get("decision")
        if planner_decision is not None:
            decision_id = planner_decision["decision_id"]
    if not isinstance(decision_id, str) or not decision_id:
        return {"completed": False}
    policy_and_execution = run_policy_and_execution(decision_id, force_execute=context.payload.force_execute)
    execution = policy_and_execution.get("execution")
    if execution and execution.get("status") == "executed":
        _record_protocol_message(
            context.run,
            from_agent="executor",
            to_agent="evaluator",
            message_type="execution_result",
            summary="Executor delivered dispatch result to evaluator",
            payload={"decision_id": decision_id, "execution_status": execution["status"]},
            lock=context.lock,
        )
        _record_timeline_event(
            context.run,
            stage="execute",
            status="completed",
            title=task.title,
            detail=f"{len(execution['executions'])}개 제어 명령을 전송했습니다",
            metadata={
                "execution_status": execution["status"],
                "agent": task.agent_name,
                "dispatch_mode": str(profile.get("dispatch_mode", "standard")),
            },
            lock=context.lock,
        )
    else:
        _record_timeline_event(
            context.run,
            stage="execute",
            status="warning",
            title=task.title,
            detail="실행이 승인 대기 중이거나 결과를 아직 받을 수 없습니다",
            metadata={"agent": task.agent_name, "dispatch_mode": str(profile.get("dispatch_mode", "standard"))},
            lock=context.lock,
        )
    return {"completed": True, "policy_and_execution": policy_and_execution, "profile": profile}


def _run_evaluator_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    container = get_container()
    profile = _agent_action_profile(context, task.agent_name)
    execution_payload = _protocol_payload(
        context.run,
        to_agent="evaluator",
        from_agent="executor",
        message_type="execution_result",
        lock=context.lock,
    )
    decision_id = execution_payload.get("decision_id")
    if not isinstance(decision_id, str) or not decision_id:
        planner_decision = context.task_outputs.get("planner", {}).get("decision")
        if planner_decision is not None:
            decision_id = planner_decision["decision_id"]
    if not isinstance(decision_id, str) or not decision_id:
        return {"completed": False}
    execution = container.repository.get_execution(decision_id)
    if execution is None:
        _record_timeline_event(
            context.run,
            stage="evaluate",
            status="warning",
            title=task.title,
            detail="실행 결과가 없어 평가 단계를 건너뛰었습니다",
            metadata={"agent": task.agent_name},
            lock=context.lock,
        )
        return {"completed": True, "evaluation": None}
    evaluation = run_evaluation(decision_id)
    _record_protocol_message(
        context.run,
        from_agent="evaluator",
        to_agent="memory",
        message_type="reflection_record",
        summary="Evaluator sent reflection to memory service",
        payload={"decision_id": decision_id, "evaluation_id": evaluation["evaluation_id"]},
        lock=context.lock,
    )
    _record_timeline_event(
        context.run,
        stage="evaluate",
        status="completed",
        title=task.title,
        detail=f"실현 절감액 {evaluation['kpi_delta']['cost_saving_krw']:.0f} KRW",
        metadata={
            "evaluation_id": evaluation["evaluation_id"],
            "agent": task.agent_name,
            "evaluation_mode": str(profile.get("evaluation_mode", "standard")),
        },
        lock=context.lock,
    )
    return {"completed": True, "evaluation": evaluation, "profile": profile}


def _run_memory_agent(context: AgentExecutionContext, task: AgentTask) -> dict:
    container = get_container()
    profile = _agent_action_profile(context, task.agent_name)
    tool_choice = _agent_tool_choice(
        context,
        task.agent_name,
        {"write_memory", "summarize_only"},
        "write_memory",
    )
    reflection_payload = _protocol_payload(
        context.run,
        to_agent="memory",
        from_agent="evaluator",
        message_type="reflection_record",
        lock=context.lock,
    )
    decision_id = reflection_payload.get("decision_id")
    evaluation_id = reflection_payload.get("evaluation_id")
    if not isinstance(decision_id, str) or not isinstance(evaluation_id, str):
        decision = context.task_outputs.get("planner", {}).get("decision")
        evaluation = context.task_outputs.get("evaluator", {}).get("evaluation")
        if evaluation is not None and decision is not None:
            decision_id = decision["decision_id"]
            evaluation_id = evaluation["evaluation_id"]
    if not isinstance(decision_id, str) or not isinstance(evaluation_id, str):
        _record_timeline_event(
            context.run,
            stage="memory",
            status="warning",
            title=task.title,
            detail="평가 결과가 없어 메모리 기록을 건너뛰었습니다",
            metadata={"agent": task.agent_name},
            lock=context.lock,
        )
        return {"completed": True}
    decision_obj = container.repository.get_decision(decision_id)
    evaluation_obj = next(
        (record for record in container.repository.list_evaluations() if record.evaluation_id == evaluation_id),
        None,
    )
    if tool_choice == "write_memory" and decision_obj is not None and evaluation_obj is not None:
        container.memory_service.write(decision_obj, evaluation_obj)
    _record_timeline_event(
        context.run,
        stage="memory",
        status="completed",
        title=task.title,
        detail=(
            f"평가 {evaluation_id}의 재사용 가능한 교훈을 저장했습니다"
            if tool_choice == "write_memory"
            else f"평가 {evaluation_id}에 대한 메모리 요약만 생성하고 저장은 생략했습니다"
        ),
        metadata={
            "agent": task.agent_name,
            "retention_mode": str(profile.get("retention_mode", "standard")),
            "tool_choice": tool_choice,
        },
        lock=context.lock,
    )
    return {"completed": True, "profile": profile, "tool_choice": tool_choice}


def _get_timeline_run(run_id: str, raise_if_missing: bool = True) -> TimelineRun | None:
    repository = get_container().repository
    latest = repository.latest_timeline_run()
    if latest is not None and latest.run_id == run_id:
        return latest
    runs = getattr(repository, "timeline_runs", None)
    if runs is not None:
        for run in runs:
            if run.run_id == run_id:
                return run
    if raise_if_missing:
        raise ValueError(f"timeline run not found: {run_id}")
    return None


def gather_external_signals(site_id: str) -> dict:
    container = get_container()
    tariff = container.tariff_connector.get_signal(site_id)
    weather = container.weather_connector.get_signal(site_id)
    dr = container.dr_connector.get_signal(site_id)
    return {
        "tariff_type": tariff.get("tariff_type"),
        "peak_price_krw": tariff.get("peak_price_krw", 0.0),
        "offpeak_price_krw": tariff.get("offpeak_price_krw", 0.0),
        "cloud_cover_risk": weather.get("cloud_cover_risk"),
        "pv_uncertainty_ratio": weather.get("pv_uncertainty_ratio", 0.0),
        "dr_active": dr.get("dr_active", False),
        "reward_krw_per_kwh": dr.get("reward_krw_per_kwh", 0.0),
        "required_reduction_kw": dr.get("required_reduction_kw", 0.0),
    }
