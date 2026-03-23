from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from packages.domain.models import (
    ActionExecutionResponse,
    AgentProtocolMessage,
    DecisionPolicyResult,
    EvaluationRecord,
    IncidentRecord,
    PlanResponse,
    SiteIngestRequest,
    TimelineRun,
)


class Repository(Protocol):
    def save_site_bundle(self, bundle: SiteIngestRequest) -> None: ...
    def get_site_bundle(self, site_id: str) -> SiteIngestRequest | None: ...
    def save_decision(self, decision: PlanResponse) -> None: ...
    def get_decision(self, decision_id: str) -> PlanResponse | None: ...
    def save_policy_result(self, decision_id: str, result: DecisionPolicyResult) -> None: ...
    def get_policy_result(self, decision_id: str) -> DecisionPolicyResult | None: ...
    def save_execution(self, decision_id: str, execution: ActionExecutionResponse) -> None: ...
    def get_execution(self, decision_id: str) -> ActionExecutionResponse | None: ...
    def save_evaluation(self, record: EvaluationRecord) -> None: ...
    def list_evaluations(self) -> list[EvaluationRecord]: ...
    def save_incident(self, incident: IncidentRecord) -> None: ...
    def list_incidents(self) -> list[IncidentRecord]: ...
    def save_replan_event(self, event: dict) -> None: ...
    @property
    def memories(self) -> list[dict]: ...
    def save_memory(self, memory: dict) -> None: ...
    @property
    def replan_events(self) -> list[dict]: ...
    def pending_approval_count(self) -> int: ...
    def last_decision_id(self) -> str | None: ...
    def save_timeline_run(self, run: TimelineRun) -> None: ...
    def latest_timeline_run(self) -> TimelineRun | None: ...
    def save_protocol_message(self, message: AgentProtocolMessage) -> None: ...
    def list_protocol_messages(self, run_id: str | None = None) -> list[AgentProtocolMessage]: ...


@dataclass
class FileRepository:
    runtime_dir: Path | None = None
    site_bundles: dict[str, SiteIngestRequest] = field(default_factory=dict)
    decisions: dict[str, PlanResponse] = field(default_factory=dict)
    policy_results: dict[str, DecisionPolicyResult] = field(default_factory=dict)
    executions: dict[str, ActionExecutionResponse] = field(default_factory=dict)
    evaluations: list[EvaluationRecord] = field(default_factory=list)
    memories: list[dict] = field(default_factory=list)
    incidents: list[IncidentRecord] = field(default_factory=list)
    replan_events: list[dict] = field(default_factory=list)
    timeline_runs: list[TimelineRun] = field(default_factory=list)
    protocol_messages: list[AgentProtocolMessage] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.runtime_dir is not None:
            self.runtime_dir.mkdir(parents=True, exist_ok=True)
            self._load_from_disk()

    def save_site_bundle(self, bundle: SiteIngestRequest) -> None:
        self.site_bundles[bundle.site.site_id] = bundle
        self._persist()

    def get_site_bundle(self, site_id: str) -> SiteIngestRequest | None:
        return self.site_bundles.get(site_id)

    def save_decision(self, decision: PlanResponse) -> None:
        self.decisions[decision.decision_id] = decision
        self._persist()

    def get_decision(self, decision_id: str) -> PlanResponse | None:
        return self.decisions.get(decision_id)

    def save_policy_result(self, decision_id: str, result: DecisionPolicyResult) -> None:
        self.policy_results[decision_id] = result
        self._persist()

    def get_policy_result(self, decision_id: str) -> DecisionPolicyResult | None:
        return self.policy_results.get(decision_id)

    def save_execution(self, decision_id: str, execution: ActionExecutionResponse) -> None:
        self.executions[decision_id] = execution
        self._persist()

    def get_execution(self, decision_id: str) -> ActionExecutionResponse | None:
        return self.executions.get(decision_id)

    def save_evaluation(self, record: EvaluationRecord) -> None:
        self.evaluations.append(record)
        self._persist()

    def list_evaluations(self) -> list[EvaluationRecord]:
        return list(self.evaluations)

    def save_memory(self, memory: dict) -> None:
        self.memories.append(memory)
        self._persist()

    def save_incident(self, incident: IncidentRecord) -> None:
        self.incidents.append(incident)
        self._persist()

    def list_incidents(self) -> list[IncidentRecord]:
        return list(self.incidents)

    def save_replan_event(self, event: dict) -> None:
        self.replan_events.append(event)
        self._persist()

    def pending_approval_count(self) -> int:
        return sum(1 for result in self.policy_results.values() if result.requires_human_approval)

    def last_decision_id(self) -> str | None:
        if not self.decisions:
            return None
        return list(self.decisions.keys())[-1]

    def save_timeline_run(self, run: TimelineRun) -> None:
        self.timeline_runs = [item for item in self.timeline_runs if item.run_id != run.run_id]
        self.timeline_runs.append(run)
        self._persist()

    def latest_timeline_run(self) -> TimelineRun | None:
        return self.timeline_runs[-1] if self.timeline_runs else None

    def save_protocol_message(self, message: AgentProtocolMessage) -> None:
        self.protocol_messages.append(message)
        self._persist()

    def list_protocol_messages(self, run_id: str | None = None) -> list[AgentProtocolMessage]:
        if run_id is None:
            return list(self.protocol_messages)
        return [message for message in self.protocol_messages if message.run_id == run_id]

    def _persist(self) -> None:
        if self.runtime_dir is None:
            return
        payload = {
            "site_bundles": {key: value.model_dump(mode="json") for key, value in self.site_bundles.items()},
            "decisions": {key: value.model_dump(mode="json") for key, value in self.decisions.items()},
            "policy_results": {key: value.model_dump(mode="json") for key, value in self.policy_results.items()},
            "executions": {key: value.model_dump(mode="json") for key, value in self.executions.items()},
            "evaluations": [value.model_dump(mode="json") for value in self.evaluations],
            "memories": self.memories,
            "incidents": [value.model_dump(mode="json") for value in self.incidents],
            "replan_events": self.replan_events,
            "timeline_runs": [value.model_dump(mode="json") for value in self.timeline_runs],
            "protocol_messages": [value.model_dump(mode="json") for value in self.protocol_messages],
        }
        (self.runtime_dir / "repository.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_from_disk(self) -> None:
        path = self.runtime_dir / "repository.json"
        if not path.exists():
            return
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.site_bundles = {
            key: SiteIngestRequest.model_validate(value) for key, value in payload.get("site_bundles", {}).items()
        }
        self.decisions = {key: PlanResponse.model_validate(value) for key, value in payload.get("decisions", {}).items()}
        self.policy_results = {
            key: DecisionPolicyResult.model_validate(value) for key, value in payload.get("policy_results", {}).items()
        }
        self.executions = {
            key: ActionExecutionResponse.model_validate(value) for key, value in payload.get("executions", {}).items()
        }
        self.evaluations = [EvaluationRecord.model_validate(value) for value in payload.get("evaluations", [])]
        self.memories = list(payload.get("memories", []))
        self.incidents = [IncidentRecord.model_validate(value) for value in payload.get("incidents", [])]
        self.replan_events = list(payload.get("replan_events", []))
        self.timeline_runs = [TimelineRun.model_validate(value) for value in payload.get("timeline_runs", [])]
        self.protocol_messages = [AgentProtocolMessage.model_validate(value) for value in payload.get("protocol_messages", [])]


class PostgresRepository:
    def __init__(self, dsn: str) -> None:
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("psycopg is required for storage_backend=postgres") from exc
        self.psycopg = psycopg
        self.dsn = dsn
        self._ensure_schema()

    @property
    def memories(self) -> list[dict]:
        return self._fetch_many_dicts("SELECT payload FROM strategy_memory ORDER BY created_at ASC")

    @property
    def replan_events(self) -> list[dict]:
        return self._fetch_many_dicts("SELECT payload FROM replan_events ORDER BY created_at ASC")

    def save_site_bundle(self, bundle: SiteIngestRequest) -> None:
        self._upsert("site_bundles", bundle.site.site_id, bundle.model_dump(mode="json"))

    def get_site_bundle(self, site_id: str) -> SiteIngestRequest | None:
        payload = self._get_by_id("site_bundles", site_id)
        return None if payload is None else SiteIngestRequest.model_validate(payload)

    def save_decision(self, decision: PlanResponse) -> None:
        self._upsert("decisions", decision.decision_id, decision.model_dump(mode="json"))

    def get_decision(self, decision_id: str) -> PlanResponse | None:
        payload = self._get_by_id("decisions", decision_id)
        return None if payload is None else PlanResponse.model_validate(payload)

    def save_policy_result(self, decision_id: str, result: DecisionPolicyResult) -> None:
        self._upsert("policy_results", decision_id, result.model_dump(mode="json"))

    def get_policy_result(self, decision_id: str) -> DecisionPolicyResult | None:
        payload = self._get_by_id("policy_results", decision_id)
        return None if payload is None else DecisionPolicyResult.model_validate(payload)

    def save_execution(self, decision_id: str, execution: ActionExecutionResponse) -> None:
        self._upsert("executions", decision_id, execution.model_dump(mode="json"))

    def get_execution(self, decision_id: str) -> ActionExecutionResponse | None:
        payload = self._get_by_id("executions", decision_id)
        return None if payload is None else ActionExecutionResponse.model_validate(payload)

    def save_evaluation(self, record: EvaluationRecord) -> None:
        self._insert_only("evaluations", record.evaluation_id, record.model_dump(mode="json"))

    def list_evaluations(self) -> list[EvaluationRecord]:
        return [EvaluationRecord.model_validate(item) for item in self._fetch_many_dicts("SELECT payload FROM evaluations ORDER BY created_at ASC")]

    def save_memory(self, memory: dict) -> None:
        self._insert_only("strategy_memory", memory.get("decision_id", "unknown"), memory)

    def save_incident(self, incident: IncidentRecord) -> None:
        self._insert_only("incidents", incident.incident_id, incident.model_dump(mode="json"))

    def list_incidents(self) -> list[IncidentRecord]:
        return [IncidentRecord.model_validate(item) for item in self._fetch_many_dicts("SELECT payload FROM incidents ORDER BY created_at ASC")]

    def save_replan_event(self, event: dict) -> None:
        event_id = f"{event.get('site_id', 'site')}_{event.get('trigger_time', 'unknown')}"
        self._insert_only("replan_events", event_id, event)

    def pending_approval_count(self) -> int:
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM policy_results WHERE (payload->>'requires_human_approval')::boolean = true"
                )
                row = cur.fetchone()
                return int(row[0]) if row else 0

    def last_decision_id(self) -> str | None:
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM decisions ORDER BY created_at DESC LIMIT 1")
                row = cur.fetchone()
                return row[0] if row else None

    def save_timeline_run(self, run: TimelineRun) -> None:
        self._upsert("timeline_runs", run.run_id, run.model_dump(mode="json"))

    def latest_timeline_run(self) -> TimelineRun | None:
        rows = self._fetch_many_dicts("SELECT payload FROM timeline_runs ORDER BY created_at ASC")
        if not rows:
            return None
        return TimelineRun.model_validate(rows[-1])

    def save_protocol_message(self, message: AgentProtocolMessage) -> None:
        self._insert_only("protocol_messages", message.message_id, message.model_dump(mode="json"))

    def list_protocol_messages(self, run_id: str | None = None) -> list[AgentProtocolMessage]:
        query = "SELECT payload FROM protocol_messages ORDER BY created_at ASC"
        messages = [AgentProtocolMessage.model_validate(item) for item in self._fetch_many_dicts(query)]
        if run_id is None:
            return messages
        return [message for message in messages if message.run_id == run_id]

    def _ensure_schema(self) -> None:
        statements = [
            "CREATE TABLE IF NOT EXISTS site_bundles (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS policy_results (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS executions (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS evaluations (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS strategy_memory (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS replan_events (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS timeline_runs (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
            "CREATE TABLE IF NOT EXISTS protocol_messages (id TEXT PRIMARY KEY, payload JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW())",
        ]
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                for statement in statements:
                    cur.execute(statement)
            conn.commit()

    def _upsert(self, table: str, identifier: str, payload: dict) -> None:
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"INSERT INTO {table} (id, payload) VALUES (%s, %s) ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, created_at = NOW()",
                    (identifier, json.dumps(payload)),
                )
            conn.commit()

    def _insert_only(self, table: str, identifier: str, payload: dict) -> None:
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"INSERT INTO {table} (id, payload) VALUES (%s, %s) ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, created_at = NOW()",
                    (identifier, json.dumps(payload)),
                )
            conn.commit()

    def _get_by_id(self, table: str, identifier: str) -> dict | None:
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(f"SELECT payload FROM {table} WHERE id = %s", (identifier,))
                row = cur.fetchone()
                return row[0] if row else None

    def _fetch_many_dicts(self, query: str) -> list[dict]:
        with self.psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                return [row[0] for row in cur.fetchall()]


InMemoryRepository = FileRepository
