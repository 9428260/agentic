from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib import error, request

from packages.common.config import Settings


@dataclass
class AzureOpenAIClient:
    settings: Settings

    @property
    def enabled(self) -> bool:
        return bool(
            self.settings.azure_openai_endpoint
            and self.settings.azure_openai_api_key
            and self.settings.azure_openai_deployment
        )

    def plan_recommendation(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        if payload.get("mode") == "deepagents_execution_wave":
            prompt = (
                "You are a deep multi-agent runtime director for an energy optimization system. "
                "Given the currently ready DAG tasks, decide which agents should execute in this wave. "
                "Return JSON only with keys: wave_summary, selected_agents, deferred_agents, agent_profiles. "
                "selected_agents and deferred_agents must be lists of agent_name strings drawn only from ready_tasks. "
                "agent_profiles must be an object keyed by agent_name with small JSON objects describing execution style. "
                "When useful, include tool_choice in each profile. "
                "Valid examples: planner_service or safe_mode_planner for planner, critic_service or heuristic_critic for critic, "
                "policy_only or policy_with_preview for policy, write_memory or summarize_only for memory. "
                "Prefer the smallest safe set that keeps progress moving."
            )
        elif payload.get("mode") == "deepagents_execution_graph":
            prompt = (
                "You are a deep multi-agent planner coordinating specialized energy agents. "
                "Return JSON only with keys: planner_summary, tasks. "
                "Each task must have: agent_name, title, rationale, depends_on. "
                "Build a DAG, not a linear chain. "
                "Use memory_context, protocol_history, and agent_catalog to decide which agents should act this cycle. "
                "Only include agents that are necessary for the current control decision."
            )
        elif payload.get("mode") == "execution_graph":
            prompt = (
                "You are the Planner Agent for an energy optimization system. "
                "Build a dynamic execution graph for this control cycle. "
                "Return JSON only with keys: planner_summary, tasks. "
                "Each task must have: agent_name, title, rationale, depends_on. "
                "Only use agent names from the provided preferred_agents list unless safety requires skipping them."
            )
        else:
            prompt = (
                "You are the Planner Agent for an energy optimization system. "
                "Choose the safest high-value candidate plan. Return JSON only with keys: "
                "recommended_plan_id, summary, rationale, confidence_adjustment."
            )
        body = {
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "max_tokens": 500,
        }
        return self._chat(body)

    def critic_review(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        prompt = (
            "You are the Critic Agent. Review the proposed energy plans skeptically. "
            "Return JSON only with keys: recommended_plan_id, weaknesses, safer_alternatives, summary."
        )
        body = {
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "max_tokens": 500,
        }
        return self._chat(body)

    def _chat(self, body: dict[str, Any]) -> dict[str, Any] | None:
        endpoint = self.settings.azure_openai_endpoint.rstrip("/")
        deployment = self.settings.azure_openai_deployment
        api_version = self.settings.azure_openai_api_version
        url = f"{endpoint}/openai/deployments/{deployment}/chat/completions?api-version={api_version}"
        req = request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "api-key": self.settings.azure_openai_api_key or "",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (error.URLError, TimeoutError, json.JSONDecodeError):
            return None
        try:
            content = data["choices"][0]["message"]["content"]
            return json.loads(content)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError):
            return None
