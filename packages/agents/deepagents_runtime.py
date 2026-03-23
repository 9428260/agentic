from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec

from packages.agents.deepagents_memory import build_memory_context
from packages.agents.deepagents_protocol import build_agent_catalog, summarize_protocol_history
from packages.common.azure_openai import AzureOpenAIClient
from packages.common.config import Settings
from packages.domain.models import AgentProtocolMessage, AgentTask, ObjectiveContext, ScenarioDefinition, StateSnapshot
from packages.memory.recall_service import SemanticRecallService


@dataclass
class DeepAgentsPlannerRuntime:
    settings: Settings
    azure_openai_client: AzureOpenAIClient | None = None
    semantic_recall_service: SemanticRecallService | None = None

    @property
    def package_available(self) -> bool:
        return find_spec("deepagents") is not None

    @property
    def enabled(self) -> bool:
        return self.settings.deepagents_enabled and self.settings.planner_backend == "deepagents"

    def recommend_execution_graph(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        scenario: ScenarioDefinition,
        memory_hints: list[str],
        draft_tasks: list[AgentTask],
        protocol_messages: list[AgentProtocolMessage] | None = None,
    ) -> dict | None:
        if not self.enabled:
            return None
        if self.azure_openai_client is None or not self.azure_openai_client.enabled:
            return None
        payload = {
            "mode": "deepagents_execution_graph",
            "site_id": snapshot.site_id,
            "scenario": scenario.model_dump(mode="json"),
            "strategy_focus": objective.strategy_focus,
            "urgency_level": objective.urgency_level,
            "external_signals": objective.external_signals,
            "memory_context": build_memory_context(snapshot, memory_hints),
            "agent_catalog": build_agent_catalog(draft_tasks, scenario),
            "protocol_history": summarize_protocol_history(protocol_messages or []),
            "semantic_recall": self._semantic_recall(snapshot),
            "deepagents": {
                "package_available": self.package_available,
                "model": self.settings.deepagents_model or self.settings.openai_model,
            },
        }
        return self.azure_openai_client.plan_recommendation(payload)

    def recommend_execution_wave(
        self,
        snapshot: StateSnapshot,
        objective: ObjectiveContext,
        scenario: ScenarioDefinition,
        ready_tasks: list[AgentTask],
        protocol_messages: list[AgentProtocolMessage] | None = None,
    ) -> dict | None:
        if not self.enabled:
            return None
        if self.azure_openai_client is None or not self.azure_openai_client.enabled:
            return None
        payload = {
            "mode": "deepagents_execution_wave",
            "site_id": snapshot.site_id,
            "scenario": scenario.model_dump(mode="json"),
            "strategy_focus": objective.strategy_focus,
            "urgency_level": objective.urgency_level,
            "external_signals": objective.external_signals,
            "ready_tasks": [
                {
                    "task_id": task.task_id,
                    "agent_name": task.agent_name,
                    "title": task.title,
                    "rationale": task.rationale,
                    "depends_on": task.depends_on,
                }
                for task in ready_tasks
            ],
            "protocol_history": summarize_protocol_history(protocol_messages or []),
            "semantic_recall": self._semantic_recall(snapshot),
            "deepagents": {
                "package_available": self.package_available,
                "model": self.settings.deepagents_model or self.settings.openai_model,
            },
        }
        return self.azure_openai_client.plan_recommendation(payload)

    def _semantic_recall(self, snapshot: StateSnapshot) -> list[dict]:
        if self.semantic_recall_service is None:
            return []
        return self.semantic_recall_service.recall_for_snapshot(snapshot, limit=5)
