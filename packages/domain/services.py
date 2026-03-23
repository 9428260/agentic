from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean
from typing import TYPE_CHECKING

from packages.common.cache import CacheStore
from packages.common.azure_openai import AzureOpenAIClient
from packages.common.config import Settings
from packages.common.repository import Repository
from packages.memory.service import VectorMemoryService
from packages.domain.models import (
    Action,
    AgentTask,
    ActionExecutionResponse,
    ActionExecutionResult,
    CandidatePlan,
    CurrentState,
    DashboardSummary,
    DecisionPolicyResult,
    DerivedState,
    EvaluationRecord,
    IncidentRecord,
    KPIResponse,
    ObjectiveContext,
    ObjectiveWeights,
    ExecutionGraph,
    PlanCriticResponse,
    PlanRequest,
    PlanResponse,
    ReplanRequest,
    ScenarioDefinition,
    SiteIngestRequest,
    StateSnapshot,
    make_id,
)
from packages.tools.optimizer_tool.service import OptimizerTool

if TYPE_CHECKING:
    from packages.agents.deepagents_runtime import DeepAgentsPlannerRuntime


class StateTranslatorService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def translate(self, bundle: SiteIngestRequest) -> StateSnapshot:
        latest = max(bundle.telemetry, key=lambda item: item.timestamp)
        forecasts = sorted(bundle.forecasts, key=lambda item: item.timestamp)
        ess_asset = next((asset for asset in bundle.assets if asset.asset_type == "ess"), None)
        max_charge = ess_asset.capacity_kw if ess_asset and ess_asset.capacity_kw else 0.0
        max_discharge = ess_asset.capacity_kw if ess_asset and ess_asset.capacity_kw else 0.0
        net_load = latest.grid_import_kw - latest.grid_export_kw
        quality = "good" if latest.meter_quality_score >= 0.8 else "degraded" if latest.meter_quality_score >= 0.6 else "poor"
        confidence = round(
            min(
                latest.meter_quality_score,
                mean([forecast.confidence for forecast in forecasts]) if forecasts else latest.meter_quality_score,
            ),
            2,
        )
        top_price = sorted(forecasts, key=lambda item: item.price_buy_forecast, reverse=True)[:3]
        peak_window = sorted({slot.timestamp.strftime("%H:%M") for slot in top_price}) or [latest.timestamp.strftime("%H:%M")]
        surplus_count = sum(1 for item in forecasts if item.pv_forecast_kw > item.load_forecast_kw)
        surplus_probability = round(surplus_count / len(forecasts), 2) if forecasts else 0.0
        risk_summary = []
        if quality != "good":
            risk_summary.append("data_quality_low")
        if latest.ess_soc <= 0.15:
            risk_summary.append("soc_near_min")
        if any(item.price_buy_forecast >= 180 for item in forecasts):
            risk_summary.append("price_spike_expected")
        affordance = ["hold"]
        if max_charge > 0:
            affordance.append("charge")
        if max_discharge > 0 and latest.ess_soc > 0.12:
            affordance.append("discharge")

        return StateSnapshot(
            snapshot_time=latest.timestamp,
            site_id=bundle.site.site_id,
            current_state=CurrentState(
                load_kw=latest.load_kw,
                pv_kw=latest.pv_kw,
                grid_import_kw=latest.grid_import_kw,
                grid_export_kw=latest.grid_export_kw,
                ess_soc=latest.ess_soc,
                ess_available_charge_kw=max_charge,
                ess_available_discharge_kw=max_discharge,
            ),
            derived_state=DerivedState(
                net_load_kw=net_load,
                predicted_peak_window=peak_window,
                pv_surplus_probability=surplus_probability,
                data_quality=quality,
                confidence_score=confidence,
                risk_summary=risk_summary,
                action_affordance=affordance,
            ),
            objective_context=ObjectiveContext(
                cost_priority=bundle.objective_weights.cost,
                pv_payback_priority=bundle.objective_weights.pv_payback,
                ess_utilization_priority=bundle.objective_weights.ess_utilization,
            ),
        )


class GoalInterpreterService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def interpret(
        self,
        snapshot: StateSnapshot,
        request: PlanRequest,
        external_signals: dict[str, str | float | bool | None] | None = None,
    ) -> ObjectiveContext:
        return self._build_context(
            snapshot,
            request.objective_weights,
            request.planning_horizon_hours,
            trigger=None,
            external_signals=external_signals,
        )

    def interpret_for_replan(
        self,
        snapshot: StateSnapshot,
        request: ReplanRequest,
        external_signals: dict[str, str | float | bool | None] | None = None,
    ) -> ObjectiveContext:
        weights = ObjectiveWeights()
        if request.trigger == "price_spike":
            weights.cost = 0.7
            weights.pv_payback = 0.15
            weights.ess_utilization = 0.15
        return self._build_context(snapshot, weights, 12, trigger=request.trigger, external_signals=external_signals)

    def _build_context(
        self,
        snapshot: StateSnapshot,
        weights: ObjectiveWeights,
        planning_horizon_hours: int,
        trigger: str | None,
        external_signals: dict[str, str | float | bool | None] | None,
    ) -> ObjectiveContext:
        signals = external_signals or {}
        urgency = "high" if "price_spike_expected" in snapshot.derived_state.risk_summary or trigger == "price_spike" or bool(signals.get("dr_active")) else "medium"
        if snapshot.derived_state.data_quality == "poor":
            focus = "safe_mode"
        elif bool(signals.get("dr_active")):
            focus = "dr_reserve"
        elif float(signals.get("pv_uncertainty_ratio", 0.0) or 0.0) > 0.3:
            focus = "conservative_pv"
        else:
            focus = "cost_saving"
        return ObjectiveContext(
            cost_priority=weights.cost,
            pv_payback_priority=weights.pv_payback,
            ess_utilization_priority=weights.ess_utilization,
            urgency_level=urgency,
            preferred_horizon_hours=planning_horizon_hours,
            strategy_focus=focus,
            external_signals=signals,
        )


class PlannerService:
    def __init__(
        self,
        settings: Settings,
        planner_config: dict,
        optimizer_tool: OptimizerTool,
        azure_openai_client: AzureOpenAIClient | None = None,
        deepagents_runtime: "DeepAgentsPlannerRuntime | None" = None,
    ) -> None:
        self.settings = settings
        self.planner_config = planner_config
        self.optimizer_tool = optimizer_tool
        self.azure_openai_client = azure_openai_client
        self.deepagents_runtime = deepagents_runtime

    def create_plan(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        bundle: SiteIngestRequest,
        memory_hints: list[str],
        trigger: str | None = None,
    ) -> PlanResponse:
        horizon = min(objective.preferred_horizon_hours, 24)
        if snapshot.derived_state.data_quality == "poor":
            candidates = self.optimizer_tool.build_candidate_plans(snapshot, bundle, "safe_mode")
            recommended = "plan_hold"
            summary = "센서 품질 저하로 보수 전략 유지"
        else:
            candidates = self.optimizer_tool.build_candidate_plans(snapshot, bundle, objective.strategy_focus)
            if memory_hints:
                for candidate in candidates:
                    candidate.assumptions.append(f"memory_hint:{memory_hints[0]}")
            if objective.external_signals.get("dr_active"):
                reward = float(objective.external_signals.get("reward_krw_per_kwh", 0.0) or 0.0)
                for candidate in candidates:
                    candidate.risk_flags.append("dr_event_active")
                    if candidate.strategy == "safe_hold":
                        candidate.expected_effect["dr_readiness_score"] = 0.9
                    else:
                        candidate.expected_effect["dr_readiness_score"] = 0.6
                        candidate.expected_effect["cost_saving_krw"] = round(
                            candidate.expected_effect.get("cost_saving_krw", 0.0) + reward * 5.0,
                            2,
                        )
            if objective.external_signals.get("cloud_cover_risk") == "high":
                for candidate in candidates:
                    if candidate.strategy == "charge_then_peak_shave":
                        candidate.expected_effect["cost_saving_krw"] = round(
                            candidate.expected_effect.get("cost_saving_krw", 0.0) * 0.85,
                            2,
                        )
                        candidate.risk_flags.append("weather_uncertainty_high")
            recommended_candidate = max(
                candidates,
                key=lambda plan: (
                    plan.expected_effect.get("cost_saving_krw", 0.0),
                    plan.expected_effect.get("peak_reduction_kw", 0.0),
                    plan.confidence,
                ),
            )
            recommended = recommended_candidate.plan_id
            summary = "오전 충전 후 피크시간 방전" if recommended_candidate.strategy == "charge_then_peak_shave" else "가격 차익 중심 전략"
            llm_result = self._llm_recommendation(snapshot, objective, candidates)
            if llm_result:
                recommended = self._resolve_plan_id(candidates, llm_result.get("recommended_plan_id"), fallback=recommended)
                summary = str(llm_result.get("summary") or summary)
                rationale = llm_result.get("rationale")
                if rationale:
                    next(plan for plan in candidates if plan.plan_id == recommended).assumptions.append(f"llm_rationale:{rationale}")
                confidence_adjustment = llm_result.get("confidence_adjustment")
                if isinstance(confidence_adjustment, (float, int)):
                    plan = next(plan for plan in candidates if plan.plan_id == recommended)
                    plan.confidence = max(0.0, min(1.0, round(plan.confidence + float(confidence_adjustment), 2)))
        return PlanResponse(
            decision_id=make_id("dec"),
            site_id=snapshot.site_id,
            summary=summary,
            candidate_plans=candidates,
            recommended_plan_id=recommended,
            objective_weights=ObjectiveWeights(
                cost=objective.cost_priority,
                pv_payback=objective.pv_payback_priority,
                ess_utilization=objective.ess_utilization_priority,
            ),
            planning_horizon_hours=horizon,
            trigger=trigger,
        )

    def build_execution_graph(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        scenario: ScenarioDefinition,
        memory_hints: list[str],
        protocol_messages: list | None = None,
    ) -> ExecutionGraph:
        fallback_tasks = self._fallback_execution_graph(snapshot, objective, scenario, memory_hints)
        deepagents_graph = self._deepagents_execution_graph(
            snapshot,
            objective,
            scenario,
            memory_hints,
            fallback_tasks,
            protocol_messages=protocol_messages,
        )
        if deepagents_graph is not None:
            return deepagents_graph
        llm_graph = self._llm_execution_graph(snapshot, objective, scenario, fallback_tasks)
        if llm_graph is not None:
            return llm_graph

        summary = f"Planner fallback selected {len(fallback_tasks)} agent tasks for scenario {scenario.name} with focus {objective.strategy_focus}"
        return ExecutionGraph(planner_summary=summary, tasks=fallback_tasks)

    def _deepagents_execution_graph(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        scenario: ScenarioDefinition,
        memory_hints: list[str],
        fallback_tasks: list[AgentTask],
        protocol_messages: list | None,
    ) -> ExecutionGraph | None:
        if self.deepagents_runtime is None:
            return None
        graph_result = self.deepagents_runtime.recommend_execution_graph(
            snapshot,
            objective,
            scenario,
            memory_hints,
            fallback_tasks,
            protocol_messages=protocol_messages,
        )
        if not graph_result:
            return None
        return self._normalize_execution_graph_result(graph_result, scenario)

    def _fallback_execution_graph(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        scenario: ScenarioDefinition,
        memory_hints: list[str],
    ) -> list[AgentTask]:
        preferred = list(scenario.preferred_agents)

        if snapshot.derived_state.data_quality == "poor":
            preferred = [agent for agent in preferred if agent in {"critic", "policy", "human_interface"}]
            preferred.insert(0, "forecast_auditor")
        if objective.external_signals.get("dr_active") and "market_agent" not in preferred:
            preferred.insert(0, "market_agent")
        if memory_hints and "planner" in preferred and "critic" in preferred:
            preferred.remove("critic")
            preferred.insert(preferred.index("planner") + 1, "critic")

        deduped: list[str] = []
        for agent in preferred:
            if agent not in deduped:
                deduped.append(agent)

        tasks = [
            AgentTask(
                agent_name=agent,
                title=self._task_title(agent),
                rationale=self._task_rationale(agent, snapshot, objective, scenario),
            )
            for agent in deduped
        ]
        task_by_agent = {task.agent_name: task for task in tasks}
        dependency_map = self._default_agent_dependencies(deduped)

        for task in tasks:
            task.depends_on = [
                task_by_agent[agent_name].task_id
                for agent_name in dependency_map.get(task.agent_name, [])
                if agent_name in task_by_agent
            ]
        return tasks

    def _llm_execution_graph(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        scenario: ScenarioDefinition,
        fallback_tasks: list[AgentTask],
    ) -> ExecutionGraph | None:
        llm_result = self._llm_graph_recommendation(snapshot, objective, scenario, fallback_tasks)
        if not llm_result:
            return None
        return self._normalize_execution_graph_result(llm_result, scenario)

    def _normalize_execution_graph_result(
        self,
        graph_result: dict,
        scenario: ScenarioDefinition,
    ) -> ExecutionGraph | None:
        raw_tasks = graph_result.get("tasks")
        if not isinstance(raw_tasks, list) or not raw_tasks:
            return None
        allowed_agents = set(scenario.preferred_agents) | {
            "goal_interpreter",
            "forecast_auditor",
            "market_agent",
            "planner",
            "optimizer",
            "critic",
            "policy",
            "human_interface",
            "executor",
            "evaluator",
            "memory",
        }
        normalized_tasks: list[AgentTask] = []
        seen_agents: set[str] = set()
        raw_dependency_map: dict[str, list[str]] = {}
        for item in raw_tasks:
            if not isinstance(item, dict):
                continue
            agent_name = item.get("agent_name")
            title = item.get("title")
            rationale = item.get("rationale")
            if not isinstance(agent_name, str) or agent_name not in allowed_agents or agent_name in seen_agents:
                continue
            if not isinstance(title, str) or not isinstance(rationale, str):
                continue
            raw_depends = item.get("depends_on")
            task = AgentTask(
                agent_name=agent_name,
                title=title,
                rationale=rationale,
            )
            normalized_tasks.append(task)
            seen_agents.add(agent_name)
            raw_dependency_map[agent_name] = [name for name in raw_depends if isinstance(raw_depends, list) and isinstance(name, str)]
        if not normalized_tasks or "planner" not in seen_agents or "policy" not in seen_agents:
            return None
        if "executor" in seen_agents and "planner" not in seen_agents:
            return None
        if "memory" in seen_agents and "evaluator" not in seen_agents:
            return None
        task_by_agent = {task.agent_name: task for task in normalized_tasks}
        default_dependency_map = self._default_agent_dependencies(list(task_by_agent))
        for task in normalized_tasks:
            resolved_dependencies: list[str] = []
            raw_depends = raw_dependency_map.get(task.agent_name, [])
            dependency_names = raw_depends or default_dependency_map.get(task.agent_name, [])
            for dependency_name in dependency_names:
                if dependency_name not in task_by_agent:
                    continue
                dependency_task = task_by_agent[dependency_name]
                if dependency_task.task_id == task.task_id:
                    continue
                if dependency_task.task_id not in resolved_dependencies:
                    resolved_dependencies.append(dependency_task.task_id)
            task.depends_on = resolved_dependencies
        if not self._is_valid_execution_graph(normalized_tasks):
            return None
        summary = graph_result.get("planner_summary")
        if not isinstance(summary, str) or not summary.strip():
            summary = f"Planner LLM selected {len(normalized_tasks)} agent tasks for scenario {scenario.name}"
        return ExecutionGraph(planner_summary=summary, tasks=normalized_tasks)

    def _llm_recommendation(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        candidates: list[CandidatePlan],
    ) -> dict | None:
        if self.azure_openai_client is None:
            return None
        payload = {
            "snapshot_time": snapshot.snapshot_time.isoformat(),
            "site_id": snapshot.site_id,
            "strategy_focus": objective.strategy_focus,
            "urgency_level": objective.urgency_level,
            "external_signals": objective.external_signals,
            "candidate_plans": [plan.model_dump(mode="json") for plan in candidates],
        }
        return self.azure_openai_client.plan_recommendation(payload)

    def _llm_graph_recommendation(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        scenario: ScenarioDefinition,
        tasks: list[AgentTask],
    ) -> dict | None:
        if self.azure_openai_client is None:
            return None
        payload = {
            "mode": "execution_graph",
            "site_id": snapshot.site_id,
            "scenario": scenario.model_dump(mode="json"),
            "strategy_focus": objective.strategy_focus,
            "urgency_level": objective.urgency_level,
            "external_signals": objective.external_signals,
            "preferred_agents": scenario.preferred_agents,
            "draft_tasks": [task.model_dump(mode="json") for task in tasks],
        }
        return self.azure_openai_client.plan_recommendation(payload)

    @staticmethod
    def _resolve_plan_id(candidates: list[CandidatePlan], suggested: str | None, fallback: str) -> str:
        valid_ids = {candidate.plan_id for candidate in candidates}
        return suggested if suggested in valid_ids else fallback

    @staticmethod
    def _task_title(agent_name: str) -> str:
        titles = {
            "goal_interpreter": "목표 해석기가 운영 목표를 정리함",
            "forecast_auditor": "예측 점검기가 리스크를 검토함",
            "market_agent": "시장 분석기가 이벤트 가치를 평가함",
            "planner": "플래너가 의사결정 계획을 생성함",
            "optimizer": "최적화기가 후보안을 확장함",
            "critic": "비판 검토기가 계획을 재검토함",
            "policy": "정책 에이전트가 제약 조건을 검증함",
            "human_interface": "운영자 인터페이스가 승인 맥락을 준비함",
            "executor": "실행기가 제어 명령을 전송함",
            "evaluator": "평가기가 실행 결과를 점수화함",
            "memory": "메모리 서비스가 회고를 저장함",
        }
        return titles.get(agent_name, f"{agent_name} executed")

    @staticmethod
    def _task_rationale(
        agent_name: str,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        scenario: ScenarioDefinition,
    ) -> str:
        if agent_name == "forecast_auditor":
            return f"PV uncertainty {objective.external_signals.get('pv_uncertainty_ratio', 0.0)} requires forecast validation"
        if agent_name == "market_agent":
            return f"Scenario {scenario.name} or DR signal requires event value assessment"
        if agent_name == "critic":
            return f"Confidence {snapshot.derived_state.confidence_score} warrants adversarial review"
        if agent_name == "human_interface":
            return "Policy-sensitive path requires operator-facing summary"
        if agent_name == "policy":
            return "Hard constraints must be validated before execution"
        if agent_name == "executor":
            return "Approved actions can now be dispatched"
        if agent_name == "evaluator":
            return "Executed actions should be scored for KPI and memory"
        if agent_name == "memory":
            return "Reflection and reusable lessons should be stored for future cycles"
        return f"Agent selected for strategy focus {objective.strategy_focus}"

    @staticmethod
    def _default_agent_dependencies(agent_names: list[str]) -> dict[str, list[str]]:
        available = set(agent_names)

        def deps(*items: str) -> list[str]:
            return [item for item in items if item in available]

        dependency_map = {
            "goal_interpreter": [],
            "forecast_auditor": [],
            "market_agent": [],
            "planner": deps("goal_interpreter", "forecast_auditor", "market_agent"),
            "optimizer": deps("planner"),
            "critic": deps("planner", "optimizer", "forecast_auditor", "market_agent"),
            "policy": deps("planner", "critic"),
            "human_interface": deps("policy"),
            "executor": deps("policy"),
            "evaluator": deps("executor"),
            "memory": deps("evaluator"),
        }
        return {agent_name: dependency_map.get(agent_name, []) for agent_name in agent_names}

    @staticmethod
    def _is_valid_execution_graph(tasks: list[AgentTask]) -> bool:
        task_by_id = {task.task_id: task for task in tasks}
        for task in tasks:
            if any(dep not in task_by_id for dep in task.depends_on):
                return False

        visited: set[str] = set()
        visiting: set[str] = set()

        def visit(task_id: str) -> bool:
            if task_id in visited:
                return True
            if task_id in visiting:
                return False
            visiting.add(task_id)
            task = task_by_id[task_id]
            for dependency_id in task.depends_on:
                if not visit(dependency_id):
                    return False
            visiting.remove(task_id)
            visited.add(task_id)
            return True

        return all(visit(task.task_id) for task in tasks)


class CriticService:
    def __init__(self, azure_openai_client: AzureOpenAIClient | None = None) -> None:
        self.azure_openai_client = azure_openai_client

    def review(self, decision: PlanResponse) -> PlanCriticResponse:
        scored_plans = sorted(
            decision.candidate_plans,
            key=self._critic_score,
            reverse=True,
        )
        plan = scored_plans[0]
        weaknesses = []
        alternatives = []
        if any(action.value_kw < 0 for action in plan.actions):
            weaknesses.append("forecast miss during discharge window can reduce expected savings")
            alternatives.append("reduce discharge power and keep reserve SOC")
        if plan.expected_effect.get("degradation_cost_krw", 0.0) > 2500:
            weaknesses.append("battery degradation cost may be too high for the expected spread")
            alternatives.append("prefer lower-throughput arbitrage plan")
        if any("data_quality_low" in risk for risk in plan.risk_flags):
            weaknesses.append("data quality degradation can invalidate schedule timing")
            alternatives.append("switch to hold strategy until sensor recovers")
        if not weaknesses:
            weaknesses.append("plan is simple but may leave ESS value unused")
            alternatives.append("test a more aggressive arbitrage schedule in simulation")
        llm_review = self._llm_review(decision)
        if llm_review:
            plan_id = llm_review.get("recommended_plan_id")
            resolved_plan_id = self.choose_recommended_plan(decision)
            if isinstance(plan_id, str) and any(candidate.plan_id == plan_id for candidate in decision.candidate_plans):
                resolved_plan_id = plan_id
            llm_weaknesses = llm_review.get("weaknesses")
            llm_alternatives = llm_review.get("safer_alternatives")
            if isinstance(llm_weaknesses, list) and llm_weaknesses:
                weaknesses = [str(item) for item in llm_weaknesses]
            if isinstance(llm_alternatives, list) and llm_alternatives:
                alternatives = [str(item) for item in llm_alternatives]
            summary = str(llm_review.get("summary") or "critic review completed")
        else:
            resolved_plan_id = plan.plan_id
            summary = "critic review completed"
        return PlanCriticResponse(
            decision_id=decision.decision_id,
            summary=summary,
            weaknesses=weaknesses,
            safer_alternatives=alternatives,
            confidence=0.82,
            recommended_plan_id=resolved_plan_id,
        )

    def choose_recommended_plan(self, decision: PlanResponse) -> str:
        return max(decision.candidate_plans, key=self._critic_score).plan_id

    def _critic_score(self, plan: CandidatePlan) -> float:
        value = plan.expected_effect.get("cost_saving_krw", 0.0)
        degradation = plan.expected_effect.get("degradation_cost_krw", 0.0)
        peak = plan.expected_effect.get("peak_reduction_kw", 0.0)
        risk_penalty = 6000.0 if "data_quality_low" in plan.risk_flags else 0.0
        return value + peak * 120.0 - degradation * 0.7 - risk_penalty + plan.confidence * 500.0

    def _llm_review(self, decision: PlanResponse) -> dict | None:
        if self.azure_openai_client is None:
            return None
        payload = {
            "decision_id": decision.decision_id,
            "site_id": decision.site_id,
            "recommended_plan_id": decision.recommended_plan_id,
            "candidate_plans": [plan.model_dump(mode="json") for plan in decision.candidate_plans],
        }
        return self.azure_openai_client.critic_review(payload)


class PolicyEngine:
    def __init__(self, policy_config: dict, autonomy_mode: str = "approval") -> None:
        self.policy_config = policy_config
        self.autonomy_mode = autonomy_mode

    def evaluate(self, decision: PlanResponse, bundle: SiteIngestRequest) -> DecisionPolicyResult:
        latest = max(bundle.telemetry, key=lambda item: item.timestamp)
        ess_policy = self.policy_config.get("ess", {})
        grid_policy = self.policy_config.get("grid", {})
        economics = self.policy_config.get("economics", {})
        approval = self.policy_config.get("approval", {})
        violations: list[dict[str, str]] = []
        warnings: list[str] = []
        requires_human = False
        expected_value = 0.0

        plan = next(plan for plan in decision.candidate_plans if plan.plan_id == decision.recommended_plan_id)
        for action in plan.actions:
            if action.action_type == "set_power" and action.value_kw < 0 and latest.ess_soc <= ess_policy.get("soc_min", 0.1):
                violations.append({"rule": "soc_min", "detail": f"current soc {latest.ess_soc:.2f} at lower bound"})
            if action.action_type == "set_power" and action.value_kw > ess_policy.get("max_charge_kw", 9999):
                violations.append({"rule": "max_charge_kw", "detail": "charge power exceeds site policy"})
            if action.action_type == "set_power" and abs(action.value_kw) > ess_policy.get("max_discharge_kw", 9999) and action.value_kw < 0:
                violations.append({"rule": "max_discharge_kw", "detail": "discharge power exceeds site policy"})
            base_net_grid_kw = latest.grid_import_kw - latest.grid_export_kw
            projected_net_grid_kw = base_net_grid_kw + action.value_kw
            projected_import = max(projected_net_grid_kw, 0.0)
            projected_export = max(-projected_net_grid_kw, 0.0)
            if projected_import > grid_policy.get("contract_power_kw", bundle.site.contract_power_kw):
                violations.append({"rule": "contract_power", "detail": "projected import exceeds contract power"})
            if projected_export > grid_policy.get("reverse_power_limit_kw", bundle.site.reverse_power_limit_kw):
                violations.append({"rule": "reverse_power_limit", "detail": "projected export exceeds reverse power limit"})
        expected_value = plan.expected_effect.get("cost_saving_krw", 0.0)
        haircut_ratio = economics.get("uncertainty_haircut_ratio", 0.0)
        risk_adjusted = expected_value * (1 - haircut_ratio)
        if risk_adjusted < economics.get("min_expected_value_krw", 0):
            violations.append({"rule": "economic_sanity", "detail": "risk-adjusted value below threshold"})
        if bundle.telemetry[-1].meter_quality_score < approval.get("require_human_if_data_quality_below", 0.6):
            requires_human = True
            warnings.append("data quality below auto-execution threshold")
        if expected_value > approval.get("require_human_if_expected_delta_krw_gt", 100000):
            requires_human = True
            warnings.append("expected delta exceeds approval threshold")
        if self.autonomy_mode in {"shadow", "approval"}:
            requires_human = True
            warnings.append(f"autonomy mode is {self.autonomy_mode}")
        if any("dr_event_active" in flag for flag in plan.risk_flags):
            warnings.append("active DR event requires careful dispatch monitoring")
        if haircut_ratio > 0:
            warnings.append(f"expected value reduced by {int(haircut_ratio * 100)}% risk haircut")
        if violations:
            return DecisionPolicyResult(
                decision_id=decision.decision_id,
                status="rejected",
                violations=violations,
                warnings=warnings,
                requires_human_approval=requires_human,
            )
        status = "approved_with_warning" if warnings else "approved"
        return DecisionPolicyResult(
            decision_id=decision.decision_id,
            status=status,
            violations=[],
            warnings=warnings,
            requires_human_approval=requires_human,
        )


class ExecutorService:
    def execute(
        self,
        decision: PlanResponse,
        actions: list[Action],
        bundle: SiteIngestRequest,
    ) -> ActionExecutionResponse:
        latest = max(bundle.telemetry, key=lambda item: item.timestamp)
        executions = []
        for action in actions:
            cost_delta = max(-action.value_kw, 0) * 900.0 + max(action.value_kw, 0) * 200.0
            soc_delta = round((-action.value_kw if action.value_kw < 0 else action.value_kw) / 200.0, 3)
            executions.append(
                ActionExecutionResult(
                    action_id=action.action_id,
                    dispatch_time=datetime.now(tz=latest.timestamp.tzinfo),
                    result_status="success",
                    actual_effect={
                        "realized_value_krw": round(cost_delta, 2),
                        "soc_delta": soc_delta,
                    },
                    rollback_flag=False,
                )
            )
        return ActionExecutionResponse(
            decision_id=decision.decision_id,
            status="executed",
            executions=executions,
        )


class EvaluatorService:
    def evaluate(self, decision: PlanResponse, execution: ActionExecutionResponse) -> EvaluationRecord:
        plan = next(plan for plan in decision.candidate_plans if plan.plan_id == decision.recommended_plan_id)
        expected = plan.expected_effect.get("cost_saving_krw", 0.0)
        actual = sum(item.actual_effect.get("realized_value_krw", 0.0) for item in execution.executions)
        gap = actual - expected
        lessons = []
        if gap < 0:
            lessons.append("realized value underperformed expectation")
        else:
            lessons.append("strategy met or exceeded expected value")
        if any("data_quality_low" in risk for risk in plan.risk_flags):
            lessons.append("data quality should stay in conservative mode")
        return EvaluationRecord(
            decision_id=decision.decision_id,
            expected_vs_actual_gap={
                "expected_cost_saving_krw": expected,
                "actual_cost_saving_krw": actual,
                "gap_krw": gap,
            },
            kpi_delta={
                "cost_saving_krw": actual,
                "plan_confidence": plan.confidence,
            },
            lessons_learned=lessons,
        )

    def summary(self, evaluations: list[EvaluationRecord]) -> KPIResponse:
        if not evaluations:
            return KPIResponse(
                evaluation_count=0,
                total_cost_saving_krw=0.0,
                average_gap_ratio=0.0,
                strategy_reuse_candidates=[],
            )
        total = sum(record.kpi_delta.get("cost_saving_krw", 0.0) for record in evaluations)
        ratios = []
        for record in evaluations:
            expected = record.expected_vs_actual_gap.get("expected_cost_saving_krw", 0.0)
            actual = record.expected_vs_actual_gap.get("actual_cost_saving_krw", 0.0)
            ratios.append(0.0 if expected == 0 else actual / expected)
        return KPIResponse(
            evaluation_count=len(evaluations),
            total_cost_saving_krw=round(total, 2),
            average_gap_ratio=round(mean(ratios), 3),
            strategy_reuse_candidates=[
                record.lessons_learned[0] for record in evaluations if record.kpi_delta.get("cost_saving_krw", 0.0) > 0
            ][:5],
        )

    def dashboard_summary(
        self,
        autonomy_mode: str,
        evaluations: list[EvaluationRecord],
        pending_approvals: int,
        incidents: list[IncidentRecord],
        replan_count: int,
        last_decision_id: str | None,
    ) -> DashboardSummary:
        kpi = self.summary(evaluations)
        return DashboardSummary(
            autonomy_mode=autonomy_mode,
            evaluation_count=kpi.evaluation_count,
            total_cost_saving_krw=kpi.total_cost_saving_krw,
            average_gap_ratio=kpi.average_gap_ratio,
            pending_approvals=pending_approvals,
            incident_count=len(incidents),
            incident_types=sorted({incident.incident_type for incident in incidents}),
            replan_count=replan_count,
            last_decision_id=last_decision_id,
        )


@dataclass
class MemoryService:
    repository: Repository
    cache_store: CacheStore
    vector_memory_service: VectorMemoryService | None = None

    def retrieve(self, snapshot: StateSnapshot) -> list[str]:
        matches = []
        if self.vector_memory_service is not None:
            semantic_results = self.vector_memory_service.search(
                self._snapshot_query_text(snapshot),
                limit=5,
                filters={"site_id": snapshot.site_id},
            )
            for result in semantic_results:
                payload = result.get("payload", {})
                lesson = payload.get("lesson")
                if not isinstance(lesson, str):
                    continue
                data_quality = payload.get("data_quality")
                if data_quality == snapshot.derived_state.data_quality or len(matches) < 2:
                    matches.append(lesson)
                if len(matches) >= 3:
                    return matches
        cached = self.cache_store.recent_memories(snapshot.site_id, limit=10)
        source = cached if cached else self.repository.memories
        for memory in reversed(source):
            if memory["site_id"] != snapshot.site_id:
                continue
            if memory["data_quality"] == snapshot.derived_state.data_quality:
                matches.append(memory["lesson"])
            if len(matches) >= 3:
                break
        return matches

    def write(self, decision: PlanResponse, record: EvaluationRecord) -> None:
        memory = {
            "site_id": decision.site_id,
            "decision_id": decision.decision_id,
            "strategy": next(plan.strategy for plan in decision.candidate_plans if plan.plan_id == decision.recommended_plan_id),
            "data_quality": "good" if not any("data quality" in lesson for lesson in record.lessons_learned) else "poor",
            "lesson": record.lessons_learned[0],
        }
        self.repository.save_memory(memory)
        self.cache_store.append_memory(decision.site_id, memory)
        if self.vector_memory_service is not None:
            self.vector_memory_service.upsert_memory(
                item_id=decision.decision_id,
                text=self._memory_text(memory),
                payload=memory,
            )

    @staticmethod
    def _snapshot_query_text(snapshot: StateSnapshot) -> str:
        return (
            f"site {snapshot.site_id} "
            f"data_quality {snapshot.derived_state.data_quality} "
            f"strategy_focus {snapshot.objective_context.strategy_focus} "
            f"risk {' '.join(snapshot.derived_state.risk_summary)} "
            f"peak_window {' '.join(snapshot.derived_state.predicted_peak_window)} "
            f"surplus_probability {snapshot.derived_state.pv_surplus_probability}"
        )

    @staticmethod
    def _memory_text(memory: dict) -> str:
        return (
            f"site {memory['site_id']} "
            f"strategy {memory['strategy']} "
            f"data_quality {memory['data_quality']} "
            f"lesson {memory['lesson']}"
        )
