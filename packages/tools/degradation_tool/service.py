from __future__ import annotations


class DegradationEstimator:
    def estimate_cycle_cost_krw(self, energy_kwh: float, health_score: float = 1.0) -> float:
        base_cycle_cost_per_kwh = 45.0
        health_multiplier = 1.0 + max(0.0, 1.0 - health_score)
        return round(abs(energy_kwh) * base_cycle_cost_per_kwh * health_multiplier, 2)
