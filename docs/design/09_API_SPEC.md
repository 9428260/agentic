# API Spec (Draft)

## 1. 목적
내부 서비스 간 통신 및 외부 운영 UI 연동을 위한 API 초안을 정의한다.

## 2. 주요 엔드포인트

### POST /v1/state/ingest
원시 상태 입력

### POST /v1/state/translate
상태 요약 생성

### POST /v1/plan
현재 상태 기준 계획 생성

### POST /v1/plan/{decision_id}/criticize
계획 반박 및 대안 생성

### POST /v1/plan/{decision_id}/policy-check
정책 검증

### POST /v1/actions/execute
액션 실행

### POST /v1/evaluations
실행 평가 저장

### GET /v1/kpi/summary
KPI 요약 조회

### POST /v1/replan
재계획 요청

## 3. /v1/plan 요청 예시

```json
{
  "site_id": "site_001",
  "snapshot_time": "2026-03-23T09:00:00+09:00",
  "objective_weights": {
    "cost": 0.5,
    "pv_payback": 0.25,
    "ess_utilization": 0.25
  },
  "planning_horizon_hours": 24
}
```

## 4. /v1/plan 응답 예시

```json
{
  "decision_id": "dec_001",
  "summary": "오전 충전 후 피크시간 방전",
  "candidate_plans": [],
  "recommended_plan_id": "plan_a"
}
```

## 5. /v1/actions/execute 요청 예시

```json
{
  "decision_id": "dec_001",
  "actions": [
    {
      "asset_id": "ess_01",
      "action_type": "set_power",
      "value_kw": -30,
      "start_time": "2026-03-23T15:00:00+09:00",
      "end_time": "2026-03-23T16:00:00+09:00"
    }
  ]
}
```

## 6. 상태 코드 원칙

- 200: 성공
- 202: 승인 대기
- 400: 요청 스키마 오류
- 409: 정책 충돌
- 422: 실행 불가 액션
- 500: 내부 오류

