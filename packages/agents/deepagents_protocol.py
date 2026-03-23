from __future__ import annotations

from packages.domain.models import AgentProtocolMessage, AgentTask, ScenarioDefinition


def build_agent_catalog(tasks: list[AgentTask], scenario: ScenarioDefinition) -> list[dict[str, str | list[str]]]:
    catalog: list[dict[str, str | list[str]]] = []
    for task in tasks:
        catalog.append(
            {
                "agent_name": task.agent_name,
                "title": task.title,
                "rationale": task.rationale,
                "depends_on": task.depends_on,
                "scenario_id": scenario.scenario_id,
            }
        )
    return catalog


def summarize_protocol_history(messages: list[AgentProtocolMessage], limit: int = 8) -> list[dict[str, str | dict]]:
    history = []
    for message in messages[-limit:]:
        history.append(
            {
                "from_agent": message.from_agent,
                "to_agent": message.to_agent,
                "message_type": message.message_type,
                "summary": message.summary,
                "payload": message.payload,
            }
        )
    return history
