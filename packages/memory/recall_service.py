from __future__ import annotations

from dataclasses import dataclass

from packages.domain.models import AgentProtocolMessage, EvaluationRecord, IncidentRecord, SemanticRecallHit, StateSnapshot
from packages.memory.service import VectorMemoryService


@dataclass
class SemanticRecallService:
    vector_memory_service: VectorMemoryService

    def index_protocol_message(self, message: AgentProtocolMessage, site_id: str | None = None) -> None:
        payload = {
            "artifact_type": "protocol_message",
            "site_id": site_id or "",
            "run_id": message.run_id or "",
            "decision_id": message.decision_id or "",
            "from_agent": message.from_agent,
            "to_agent": message.to_agent,
            "message_type": message.message_type,
            "summary": message.summary,
        }
        self.vector_memory_service.upsert_memory(
            item_id=message.message_id,
            text=self._protocol_text(message, site_id),
            payload=payload,
        )

    def index_evaluation(self, record: EvaluationRecord, site_id: str, strategy: str | None = None) -> None:
        payload = {
            "artifact_type": "evaluation",
            "site_id": site_id,
            "decision_id": record.decision_id,
            "evaluation_id": record.evaluation_id,
            "strategy": strategy or "",
            "lesson": record.lessons_learned[0] if record.lessons_learned else "",
        }
        self.vector_memory_service.upsert_memory(
            item_id=record.evaluation_id,
            text=self._evaluation_text(record, site_id, strategy),
            payload=payload,
        )

    def index_incident(self, incident: IncidentRecord) -> None:
        payload = {
            "artifact_type": "incident",
            "site_id": incident.site_id,
            "incident_id": incident.incident_id,
            "incident_type": incident.incident_type,
            "severity": incident.severity,
            "message": incident.message,
        }
        self.vector_memory_service.upsert_memory(
            item_id=incident.incident_id,
            text=self._incident_text(incident),
            payload=payload,
        )

    def recall_for_snapshot(self, snapshot: StateSnapshot, limit: int = 5) -> list[dict]:
        query_text = (
            f"site {snapshot.site_id} "
            f"data_quality {snapshot.derived_state.data_quality} "
            f"strategy_focus {snapshot.objective_context.strategy_focus} "
            f"risk {' '.join(snapshot.derived_state.risk_summary)}"
        )
        return self.vector_memory_service.search(
            query_text,
            limit=limit,
            filters={"site_id": snapshot.site_id},
        )

    def recall_hits_for_snapshot(self, snapshot: StateSnapshot, limit: int = 5) -> list[SemanticRecallHit]:
        results = self.recall_for_snapshot(snapshot, limit=limit)
        hits: list[SemanticRecallHit] = []
        for item in results:
            payload = item.get("payload", {})
            artifact_type = str(payload.get("artifact_type", "memory"))
            hits.append(
                SemanticRecallHit(
                    item_id=str(item.get("item_id", "")),
                    score=float(item.get("score", 0.0) or 0.0),
                    artifact_type=artifact_type,
                    title=self._title_for_payload(payload),
                    summary=self._summary_for_payload(payload),
                    metadata=self._metadata_for_payload(payload),
                )
            )
        return hits

    @staticmethod
    def _protocol_text(message: AgentProtocolMessage, site_id: str | None) -> str:
        return (
            f"site {site_id or ''} "
            f"protocol {message.from_agent} {message.to_agent} {message.message_type} "
            f"summary {message.summary} "
            f"payload {' '.join(f'{key} {value}' for key, value in message.payload.items())}"
        )

    @staticmethod
    def _evaluation_text(record: EvaluationRecord, site_id: str, strategy: str | None) -> str:
        return (
            f"site {site_id} "
            f"strategy {strategy or ''} "
            f"evaluation decision {record.decision_id} "
            f"lesson {' '.join(record.lessons_learned)} "
            f"gap {' '.join(f'{key} {value}' for key, value in record.expected_vs_actual_gap.items())}"
        )

    @staticmethod
    def _incident_text(incident: IncidentRecord) -> str:
        return (
            f"site {incident.site_id} "
            f"incident {incident.incident_type} severity {incident.severity} "
            f"message {incident.message} "
            f"context {' '.join(f'{key} {value}' for key, value in incident.context.items())}"
        )

    @staticmethod
    def _title_for_payload(payload: dict) -> str:
        artifact_type = str(payload.get("artifact_type", "memory"))
        if artifact_type == "protocol_message":
            return f"{payload.get('from_agent', 'agent')} -> {payload.get('to_agent', 'agent')}"
        if artifact_type == "evaluation":
            strategy = str(payload.get("strategy", "")).strip()
            return f"Evaluation: {strategy or 'strategy review'}"
        if artifact_type == "incident":
            return f"Incident: {payload.get('incident_type', 'unknown')}"
        return "Semantic memory hit"

    @staticmethod
    def _summary_for_payload(payload: dict) -> str:
        artifact_type = str(payload.get("artifact_type", "memory"))
        if artifact_type == "protocol_message":
            return str(payload.get("summary", "Protocol handoff"))
        if artifact_type == "evaluation":
            return str(payload.get("lesson", "Evaluation lesson"))
        if artifact_type == "incident":
            return str(payload.get("message", "Incident record"))
        return str(payload.get("lesson", "Memory lesson"))

    @staticmethod
    def _metadata_for_payload(payload: dict) -> dict[str, str | float | int | bool | None]:
        keys = (
            "site_id",
            "decision_id",
            "evaluation_id",
            "run_id",
            "from_agent",
            "to_agent",
            "message_type",
            "strategy",
            "severity",
        )
        return {
            key: value
            for key, value in payload.items()
            if key in keys and (isinstance(value, (str, float, int, bool)) or value is None)
        }
