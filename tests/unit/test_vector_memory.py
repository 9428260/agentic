from datetime import datetime

from packages.common.cache import LocalCacheStore
from packages.common.repository import FileRepository
from packages.domain.models import (
    CandidatePlan,
    CurrentState,
    DerivedState,
    EvaluationRecord,
    ObjectiveContext,
    ObjectiveWeights,
    PlanResponse,
    StateSnapshot,
)
from packages.domain.services import MemoryService
from packages.memory.embedding_service import DeterministicEmbeddingService
from packages.memory.service import VectorMemoryService
from packages.memory.vector_store import LocalVectorStore


def _snapshot() -> StateSnapshot:
    return StateSnapshot(
        snapshot_time=datetime.fromisoformat("2026-03-24T09:00:00+09:00"),
        site_id="site_001",
        current_state=CurrentState(
            load_kw=120,
            pv_kw=20,
            grid_import_kw=100,
            grid_export_kw=0,
            ess_soc=0.5,
            ess_available_charge_kw=50,
            ess_available_discharge_kw=50,
        ),
        derived_state=DerivedState(
            net_load_kw=100,
            predicted_peak_window=["16:00", "17:00"],
            pv_surplus_probability=0.2,
            data_quality="good",
            confidence_score=0.9,
            risk_summary=["price_spike_expected"],
            action_affordance=["charge", "discharge"],
        ),
        objective_context=ObjectiveContext(
            cost_priority=0.6,
            pv_payback_priority=0.2,
            ess_utilization_priority=0.2,
            strategy_focus="cost_saving",
        ),
    )


def test_vector_memory_service_returns_semantic_matches() -> None:
    service = VectorMemoryService(
        embedding_service=DeterministicEmbeddingService(16),
        vector_store=LocalVectorStore(),
        top_k=3,
    )
    service.upsert_memory(
        "mem_1",
        "site site_001 strategy charge_then_peak_shave data_quality good lesson preserve reserve for price spike",
        {"site_id": "site_001", "lesson": "preserve reserve for price spike", "data_quality": "good"},
    )
    service.upsert_memory(
        "mem_2",
        "site site_001 strategy safe_hold data_quality poor lesson wait for sensor recovery",
        {"site_id": "site_001", "lesson": "wait for sensor recovery", "data_quality": "poor"},
    )

    results = service.search(
        "site site_001 data_quality good strategy_focus cost_saving risk price_spike_expected",
        filters={"site_id": "site_001"},
    )

    assert results
    assert results[0]["payload"]["lesson"] == "preserve reserve for price spike"


def test_memory_service_prefers_vector_memory_before_cache_fallback() -> None:
    repository = FileRepository()
    cache_store = LocalCacheStore()
    vector_memory = VectorMemoryService(
        embedding_service=DeterministicEmbeddingService(16),
        vector_store=LocalVectorStore(),
        top_k=3,
    )
    memory_service = MemoryService(repository, cache_store, vector_memory_service=vector_memory)
    decision = PlanResponse(
        decision_id="dec_001",
        site_id="site_001",
        summary="test",
        candidate_plans=[
            CandidatePlan(
                plan_id="plan_001",
                strategy="charge_then_peak_shave",
                actions=[],
                expected_effect={"cost_saving_krw": 1000.0},
                assumptions=[],
                confidence=0.9,
            )
        ],
        recommended_plan_id="plan_001",
        objective_weights=ObjectiveWeights(),
        planning_horizon_hours=24,
    )
    record = EvaluationRecord(
        decision_id="dec_001",
        expected_vs_actual_gap={"expected_cost_saving_krw": 1000.0, "actual_cost_saving_krw": 1100.0, "gap_krw": 100.0},
        kpi_delta={"cost_saving_krw": 1100.0},
        lessons_learned=["preserve reserve for price spike"],
    )
    memory_service.write(decision, record)
    cache_store.append_memory(
        "site_001",
        {
            "site_id": "site_001",
            "decision_id": "dec_999",
            "strategy": "safe_hold",
            "data_quality": "good",
            "lesson": "fallback cached lesson",
        },
    )

    matches = memory_service.retrieve(_snapshot())

    assert matches
    assert matches[0] == "preserve reserve for price spike"
