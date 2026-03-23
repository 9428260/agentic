from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def make_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


class ObjectiveWeights(BaseModel):
    cost: float = 0.5
    pv_payback: float = 0.25
    ess_utilization: float = 0.25


class Site(BaseModel):
    site_id: str
    timezone: str = "Asia/Seoul"
    tariff_plan_id: str = "tou_a"
    contract_power_kw: float
    reverse_power_limit_kw: float


class Asset(BaseModel):
    asset_id: str
    site_id: str
    asset_type: Literal["pv", "ess", "meter", "inverter", "flexible_load"]
    capacity_kwh: float | None = None
    capacity_kw: float | None = None
    min_soc: float | None = None
    max_soc: float | None = None
    efficiency: float | None = None
    health_score: float = 1.0


class TelemetryPoint(BaseModel):
    timestamp: datetime
    site_id: str
    load_kw: float
    pv_kw: float
    ess_soc: float
    ess_charge_kw: float = 0.0
    ess_discharge_kw: float = 0.0
    grid_import_kw: float
    grid_export_kw: float = 0.0
    meter_quality_score: float = 1.0


class ForecastPoint(BaseModel):
    timestamp: datetime
    horizon_slot: int
    load_forecast_kw: float
    pv_forecast_kw: float
    price_buy_forecast: float
    price_sell_forecast: float = 0.0
    weather_features: dict[str, float] = Field(default_factory=dict)
    confidence: float = 0.8


class SiteIngestRequest(BaseModel):
    site: Site
    assets: list[Asset] = Field(default_factory=list)
    telemetry: list[TelemetryPoint]
    forecasts: list[ForecastPoint] = Field(default_factory=list)
    objective_weights: ObjectiveWeights = Field(default_factory=ObjectiveWeights)


class CurrentState(BaseModel):
    load_kw: float
    pv_kw: float
    grid_import_kw: float
    grid_export_kw: float
    ess_soc: float
    ess_available_charge_kw: float
    ess_available_discharge_kw: float


class DerivedState(BaseModel):
    net_load_kw: float
    predicted_peak_window: list[str]
    pv_surplus_probability: float
    data_quality: str
    confidence_score: float
    risk_summary: list[str]
    action_affordance: list[str]


class ObjectiveContext(BaseModel):
    cost_priority: float
    pv_payback_priority: float
    ess_utilization_priority: float
    urgency_level: str = "medium"
    preferred_horizon_hours: int = 24
    strategy_focus: str = "balanced"
    external_signals: dict[str, str | float | bool | None] = Field(default_factory=dict)


class StateSnapshot(BaseModel):
    snapshot_time: datetime
    site_id: str
    current_state: CurrentState
    derived_state: DerivedState
    objective_context: ObjectiveContext


class Action(BaseModel):
    action_id: str = Field(default_factory=lambda: make_id("act"))
    asset_id: str
    action_type: Literal["set_power", "hold", "curtail_pv"]
    value_kw: float
    start_time: datetime
    end_time: datetime
    safety_bounds: dict[str, float] = Field(default_factory=dict)


class CandidatePlan(BaseModel):
    plan_id: str
    strategy: str
    actions: list[Action]
    expected_effect: dict[str, float]
    assumptions: list[str]
    confidence: float
    risk_flags: list[str] = Field(default_factory=list)


class PlanRequest(BaseModel):
    site_id: str
    snapshot_time: datetime
    objective_weights: ObjectiveWeights = Field(default_factory=ObjectiveWeights)
    planning_horizon_hours: int = 24


class ReplanRequest(BaseModel):
    site_id: str
    trigger: str
    severity: Literal["low", "medium", "high"] = "medium"
    trigger_time: datetime


class PlanResponse(BaseModel):
    decision_id: str
    site_id: str
    summary: str
    candidate_plans: list[CandidatePlan]
    recommended_plan_id: str
    objective_weights: ObjectiveWeights
    planning_horizon_hours: int
    trigger: str | None = None


class AgentTask(BaseModel):
    task_id: str = Field(default_factory=lambda: make_id("task"))
    agent_name: str
    title: str
    rationale: str
    depends_on: list[str] = Field(default_factory=list)
    status: Literal["planned", "completed", "skipped"] = "planned"


class ExecutionGraph(BaseModel):
    graph_id: str = Field(default_factory=lambda: make_id("graph"))
    planner_summary: str
    tasks: list[AgentTask]


class PlanCriticResponse(BaseModel):
    decision_id: str
    summary: str
    weaknesses: list[str]
    safer_alternatives: list[str]
    confidence: float
    recommended_plan_id: str | None = None


class DecisionPolicyResult(BaseModel):
    decision_id: str
    status: Literal["approved", "approved_with_warning", "rejected"]
    violations: list[dict[str, str]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    requires_human_approval: bool = False


class ActionExecutionRequest(BaseModel):
    decision_id: str
    actions: list[Action]
    force_execute: bool = False


class ActionExecutionResult(BaseModel):
    action_id: str
    dispatch_time: datetime
    result_status: Literal["success", "skipped"]
    actual_effect: dict[str, float]
    rollback_flag: bool = False


class ActionExecutionResponse(BaseModel):
    decision_id: str
    status: Literal["executed", "pending_approval"]
    executions: list[ActionExecutionResult]


class EvaluationCreateRequest(BaseModel):
    decision_id: str


class EvaluationRecord(BaseModel):
    evaluation_id: str = Field(default_factory=lambda: make_id("eval"))
    decision_id: str
    expected_vs_actual_gap: dict[str, float]
    kpi_delta: dict[str, float]
    lessons_learned: list[str]


class KPIResponse(BaseModel):
    evaluation_count: int
    total_cost_saving_krw: float
    average_gap_ratio: float
    strategy_reuse_candidates: list[str]


class IncidentRecord(BaseModel):
    incident_id: str = Field(default_factory=lambda: make_id("inc"))
    incident_type: str
    severity: Literal["low", "medium", "high"]
    site_id: str
    message: str
    created_at: datetime
    context: dict[str, str | float | int | bool] = Field(default_factory=dict)


class DashboardSummary(BaseModel):
    autonomy_mode: str
    evaluation_count: int
    total_cost_saving_krw: float
    average_gap_ratio: float
    pending_approvals: int
    incident_count: int
    incident_types: list[str]
    replan_count: int
    last_decision_id: str | None = None


class TimelineEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: make_id("evt"))
    event_time: datetime
    stage: str
    status: Literal["completed", "warning", "rejected", "running"]
    title: str
    detail: str
    metadata: dict[str, str | float | int | bool | None] = Field(default_factory=dict)


class AgentProtocolMessage(BaseModel):
    message_id: str = Field(default_factory=lambda: make_id("msg"))
    created_at: datetime
    run_id: str | None = None
    decision_id: str | None = None
    from_agent: str
    to_agent: str
    message_type: str
    summary: str
    payload: dict[str, str | float | int | bool | None] = Field(default_factory=dict)


class SemanticRecallHit(BaseModel):
    item_id: str
    score: float
    artifact_type: str
    title: str
    summary: str
    metadata: dict[str, str | float | int | bool | None] = Field(default_factory=dict)


class TimelineRun(BaseModel):
    run_id: str = Field(default_factory=lambda: make_id("run"))
    site_id: str
    scenario_id: str = "tou_optimization"
    scenario_name: str = "TOU Optimization"
    active_agents: list[str] = Field(default_factory=list)
    started_at: datetime
    completed_at: datetime | None = None
    status: Literal["running", "completed", "failed"]
    decision_id: str | None = None
    execution_graph: ExecutionGraph | None = None
    events: list[TimelineEvent] = Field(default_factory=list)
    protocol_messages: list[AgentProtocolMessage] = Field(default_factory=list)
    semantic_recall: list[SemanticRecallHit] = Field(default_factory=list)


class DemoRunRequest(BaseModel):
    site_id: str = "site_001"
    sample_path: str = "data/samples/site_001_ingest.json"
    force_execute: bool = True
    scenario_id: str = "tou_optimization"


class DemoRunResponse(BaseModel):
    run: TimelineRun
    summary: DashboardSummary
    kpi: KPIResponse


class ScenarioDefinition(BaseModel):
    scenario_id: str
    name: str
    description: str
    preferred_agents: list[str]
    trigger: str
    strategy_focus: str
