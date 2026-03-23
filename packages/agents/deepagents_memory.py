from __future__ import annotations

from packages.domain.models import StateSnapshot


def build_memory_context(snapshot: StateSnapshot, memory_hints: list[str]) -> dict[str, object]:
    return {
        "site_id": snapshot.site_id,
        "snapshot_time": snapshot.snapshot_time.isoformat(),
        "risk_summary": list(snapshot.derived_state.risk_summary),
        "data_quality": snapshot.derived_state.data_quality,
        "memory_hints": memory_hints[:5],
    }
