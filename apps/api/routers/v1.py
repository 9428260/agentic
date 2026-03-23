from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response, status

from packages.common.bootstrap import get_container
from packages.common.workflow import gather_external_signals
from packages.domain.models import (
    ActionExecutionRequest,
    ActionExecutionResponse,
    DashboardSummary,
    DecisionPolicyResult,
    EvaluationCreateRequest,
    EvaluationRecord,
    IncidentRecord,
    KPIResponse,
    PlanCriticResponse,
    PlanRequest,
    PlanResponse,
    ReplanRequest,
    SiteIngestRequest,
    StateSnapshot,
)

router = APIRouter()


@router.post("/state/ingest", status_code=status.HTTP_202_ACCEPTED)
def ingest_state(payload: SiteIngestRequest) -> dict[str, str]:
    container = get_container()
    container.repository.save_site_bundle(payload)
    return {"status": "accepted", "site_id": payload.site.site_id}


@router.post("/state/translate", response_model=StateSnapshot)
def translate_state(site_id: str) -> StateSnapshot:
    container = get_container()
    bundle = container.repository.get_site_bundle(site_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="site bundle not found")
    return container.state_translator.translate(bundle)


@router.post("/plan", response_model=PlanResponse)
def create_plan(payload: PlanRequest) -> PlanResponse:
    container = get_container()
    bundle = container.repository.get_site_bundle(payload.site_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="site bundle not found")
    snapshot = container.state_translator.translate(bundle)
    objective = container.goal_interpreter.interpret(
        snapshot,
        payload,
        external_signals=gather_external_signals(payload.site_id),
    )
    memory_hints = container.memory_service.retrieve(snapshot)
    decision = container.planner.create_plan(snapshot, objective, bundle, memory_hints)
    decision.recommended_plan_id = container.critic.choose_recommended_plan(decision)
    container.repository.save_decision(decision)
    return decision


@router.post("/plan/{decision_id}/criticize", response_model=PlanCriticResponse)
def criticize_plan(decision_id: str) -> PlanCriticResponse:
    container = get_container()
    decision = container.repository.get_decision(decision_id)
    if decision is None:
        raise HTTPException(status_code=404, detail="decision not found")
    return container.critic.review(decision)


@router.post("/plan/{decision_id}/policy-check", response_model=DecisionPolicyResult)
def policy_check(decision_id: str, response: Response) -> DecisionPolicyResult:
    container = get_container()
    decision = container.repository.get_decision(decision_id)
    if decision is None:
        raise HTTPException(status_code=404, detail="decision not found")
    bundle = container.repository.get_site_bundle(decision.site_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="site bundle not found")
    result = container.policy_engine.evaluate(decision, bundle)
    container.repository.save_policy_result(decision_id, result)
    if result.status == "rejected":
        container.repository.save_incident(
            IncidentRecord(
                incident_type="policy_violation",
                severity="high",
                site_id=decision.site_id,
                message="decision rejected by policy engine",
                created_at=datetime.now(timezone.utc),
                context={"decision_id": decision_id, "violation_count": len(result.violations)},
            )
        )
    elif result.requires_human_approval:
        container.repository.save_incident(
            IncidentRecord(
                incident_type="approval_required",
                severity="medium",
                site_id=decision.site_id,
                message="decision requires human approval before execution",
                created_at=datetime.now(timezone.utc),
                context={"decision_id": decision_id},
            )
        )
    if result.requires_human_approval:
        response.status_code = status.HTTP_202_ACCEPTED
    elif result.status == "rejected":
        response.status_code = status.HTTP_409_CONFLICT
    return result


@router.post("/actions/execute", response_model=ActionExecutionResponse)
def execute_actions(payload: ActionExecutionRequest, response: Response) -> ActionExecutionResponse:
    container = get_container()
    decision = container.repository.get_decision(payload.decision_id)
    if decision is None:
        raise HTTPException(status_code=404, detail="decision not found")
    bundle = container.repository.get_site_bundle(decision.site_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="site bundle not found")
    policy = container.repository.get_policy_result(payload.decision_id)
    if policy is None:
        raise HTTPException(status_code=409, detail="policy check required")
    if policy.status == "rejected":
        raise HTTPException(status_code=409, detail="decision rejected by policy")
    if policy.requires_human_approval and not payload.force_execute:
        response.status_code = status.HTTP_202_ACCEPTED
        return ActionExecutionResponse(
            decision_id=payload.decision_id,
            status="pending_approval",
            executions=[],
        )
    execution = container.executor.execute(decision, payload.actions, bundle)
    container.repository.save_execution(payload.decision_id, execution)
    return execution


@router.post("/evaluations", response_model=EvaluationRecord)
def create_evaluation(payload: EvaluationCreateRequest) -> EvaluationRecord:
    container = get_container()
    decision = container.repository.get_decision(payload.decision_id)
    execution = container.repository.get_execution(payload.decision_id)
    if decision is None or execution is None:
        raise HTTPException(status_code=404, detail="decision or execution not found")
    record = container.evaluator.evaluate(decision, execution)
    container.repository.save_evaluation(record)
    container.memory_service.write(decision, record)
    return record


@router.get("/kpi/summary", response_model=KPIResponse)
def kpi_summary() -> KPIResponse:
    container = get_container()
    return container.evaluator.summary(container.repository.list_evaluations())


@router.get("/dashboard/summary", response_model=DashboardSummary)
def dashboard_summary() -> DashboardSummary:
    container = get_container()
    from packages.common.config import get_settings

    settings = get_settings()
    return container.evaluator.dashboard_summary(
        autonomy_mode=settings.autonomy_mode,
        evaluations=container.repository.list_evaluations(),
        pending_approvals=container.repository.pending_approval_count(),
        incidents=container.repository.list_incidents(),
        replan_count=container.cache_store.replan_count() or len(container.repository.replan_events),
        last_decision_id=container.repository.last_decision_id(),
    )


@router.get("/incidents", response_model=list[IncidentRecord])
def list_incidents() -> list[IncidentRecord]:
    container = get_container()
    return container.repository.list_incidents()


@router.post("/replan", response_model=PlanResponse)
def replan(payload: ReplanRequest) -> PlanResponse:
    container = get_container()
    bundle = container.repository.get_site_bundle(payload.site_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="site bundle not found")
    container.repository.save_replan_event(payload.model_dump(mode="json"))
    container.cache_store.append_replan_event(payload.site_id, payload.model_dump(mode="json"))
    snapshot = container.state_translator.translate(bundle)
    objective = container.goal_interpreter.interpret_for_replan(
        snapshot,
        payload,
        external_signals=gather_external_signals(payload.site_id),
    )
    memory_hints = container.memory_service.retrieve(snapshot)
    decision = container.planner.create_plan(snapshot, objective, bundle, memory_hints, trigger=payload.trigger)
    decision.recommended_plan_id = container.critic.choose_recommended_plan(decision)
    container.repository.save_decision(decision)
    return decision
