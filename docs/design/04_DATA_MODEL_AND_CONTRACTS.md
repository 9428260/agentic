# Data Model and Contracts

## 1. 데이터 설계 원칙

- 원시 데이터와 해석 데이터를 분리한다.
- 모든 의사결정은 특정 시점의 state snapshot에 연결된다.
- 액션은 계획, 승인, 실행, 결과 단계를 모두 남긴다.

## 2. 핵심 엔터티

### 2.1 Site
- site_id
- timezone
- tariff_plan_id
- contract_power_kw
- reverse_power_limit_kw

### 2.2 Asset
- asset_id
- site_id
- asset_type: pv | ess | meter | inverter | flexible_load
- capacity_kwh / capacity_kw
- min_soc / max_soc
- efficiency
- health_score

### 2.3 Telemetry
- timestamp
- site_id
- load_kw
- pv_kw
- ess_soc
- ess_charge_kw
- ess_discharge_kw
- grid_import_kw
- grid_export_kw
- meter_quality_score

### 2.4 Forecast
- timestamp
- horizon_slot
- load_forecast_kw
- pv_forecast_kw
- price_buy_forecast
- price_sell_forecast
- weather_features
- confidence

### 2.5 Decision
- decision_id
- state_snapshot_id
- objective_weights
- plan_summary
- chosen_actions
- expected_effect
- policy_result
- approved_by

### 2.6 Action Execution
- action_id
- decision_id
- command_payload
- dispatch_time
- result_status
- actual_effect
- rollback_flag

### 2.7 Evaluation Record
- evaluation_id
- decision_id
- expected_vs_actual_gap
- kpi_delta
- lessons_learned

## 3. State Snapshot 예시

```json
{
  "snapshot_time": "2026-03-23T09:00:00+09:00",
  "site_id": "site_001",
  "current_state": {
    "load_kw": 122.4,
    "pv_kw": 18.1,
    "grid_import_kw": 104.3,
    "grid_export_kw": 0.0,
    "ess_soc": 0.42,
    "ess_available_charge_kw": 50,
    "ess_available_discharge_kw": 50
  },
  "derived_state": {
    "net_load_kw": 104.3,
    "predicted_peak_window": ["15:00", "18:00"],
    "pv_surplus_probability": 0.63,
    "data_quality": "good"
  },
  "objective_context": {
    "cost_priority": 0.5,
    "pv_payback_priority": 0.25,
    "ess_utilization_priority": 0.25
  }
}
```

## 4. 이벤트 스키마

### 4.1 Replan Event
```json
{
  "event_type": "replan_requested",
  "trigger": "price_spike",
  "site_id": "site_001",
  "trigger_time": "2026-03-23T13:15:00+09:00",
  "severity": "high"
}
```

### 4.2 Policy Violation Event
```json
{
  "event_type": "policy_violation",
  "decision_id": "dec_001",
  "violations": [
    {"rule": "soc_min", "detail": "predicted soc 0.08 below 0.10"}
  ]
}
```

## 5. Planner 출력 계약

```json
{
  "decision_id": "dec_001",
  "candidate_plans": [
    {
      "plan_id": "plan_a",
      "strategy": "charge_then_peak_shave",
      "actions": [],
      "expected_effect": {},
      "assumptions": [],
      "confidence": 0.76
    }
  ]
}
```

## 6. Executor 입력 계약

```json
{
  "action_id": "act_001",
  "asset_id": "ess_01",
  "action_type": "set_power",
  "value_kw": -35,
  "start_time": "2026-03-23T15:00:00+09:00",
  "end_time": "2026-03-23T16:00:00+09:00",
  "safety_bounds": {
    "soc_min": 0.15,
    "soc_max": 0.9
  }
}
```

## 7. 권장 DB 테이블

- sites
- assets
- telemetry_15m
- forecasts_15m
- tariffs
- policy_rules
- decisions
- candidate_plans
- action_executions
- evaluations
- incidents
- strategy_memory

