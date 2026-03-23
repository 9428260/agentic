# System Architecture

## 1. 아키텍처 개요

본 시스템은 아래 6개 계층으로 구성된다.

1. **Data Plane**: 현장 및 외부 데이터 수집
2. **Cognition Plane**: 상태 해석, 목표 해석, 계획 생성
3. **Optimization Plane**: 정량 최적화, 시뮬레이션, 대안 비교
4. **Governance Plane**: 정책 검증, 승인, 리스크 차단
5. **Execution Plane**: 제어 명령 실행 및 결과 수집
6. **Learning Plane**: KPI 평가, 메모리 축적, 전략 개선

## 2. 논리 아키텍처

```text
[Field Devices / EMS / SCADA / Meter / Weather / Tariff / DR]
                       │
                       ▼
              Ingestion & Validation Layer
                       │
                       ▼
                State Translator Service
                       │
         ┌─────────────┴─────────────┐
         ▼                           ▼
   Goal Interpreter            Context Builder
         │                           │
         └─────────────┬─────────────┘
                       ▼
                 Planner Agent
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
  Optimizer Agent  Critic Agent  Memory Retriever
          │            │            │
          └──────┬─────┴─────┬──────┘
                 ▼           ▼
              Policy Engine  Risk Engine
                 │           │
                 └─────┬─────┘
                       ▼
                    Executor
                       │
                       ▼
           Site Controller / Simulator / API
                       │
                       ▼
         Evaluator + Logger + Strategy Memory
```

## 3. 설계 원칙

### 3.1 Planner 중심 구조
하나의 중앙 오케스트레이터가 모든 것을 고정 순서로 지시하는 구조보다, **Planner Agent가 목표 기반으로 필요한 도구와 서브에이전트를 선택적으로 호출**하는 구조를 채택한다.

### 3.2 툴 호출형 자율성
에이전트는 다음 도구를 상황에 따라 자율 호출한다.
- forecast tool
- tariff tool
- optimizer tool
- battery degradation estimator
- policy checker
- simulator
- memory retriever
- action executor

### 3.3 이벤트 기반 재계획
다음 이벤트에서 재계획이 발생한다.
- 가격 급변
- PV 예측 급변
- DR 이벤트
- ESS 상태 변화
- 센서 신뢰도 저하
- 정책 업데이트
- 실행 실패

## 4. 런타임 컴포넌트

### 4.1 Ingestion Service
- 시계열 수집
- 단위 정규화
- 품질 검사
- 지연/결측 표시

### 4.2 State Translator
입력:
- 최근 N 슬롯 시계열
- 예측 데이터
- 설비 상태

출력:
- compressed state JSON
- risk summary
- action affordance
- confidence score

### 4.3 Goal Interpreter
입력:
- 사업 목표 가중치
- 당일 요금제
- 예측
- 정책

출력:
- objective weights
- planning horizon
- action urgency

### 4.4 Planner Agent
역할:
- 현재 목표에 맞는 전략 생성
- 호출할 하위 도구/에이전트 선택
- 후보 계획 생성

### 4.5 Optimizer Agent
역할:
- 수리최적화 또는 제약 기반 탐색
- 비용/수익/열화/리스크 반영
- 후보 action schedule 출력

### 4.6 Critic Agent
역할:
- 반대 시각에서 계획 검토
- 취약점 탐지
- 더 보수적/공격적 대안 제안

### 4.7 Policy Engine
역할:
- 하드 제약 검증
- 승인 임계값 판단
- explainable rejection reason 출력

### 4.8 Executor
역할:
- 명령 변환
- idempotent execution
- 결과 확인
- 실패 시 재시도/중단

### 4.9 Evaluator
역할:
- 기대값 대비 실적 비교
- KPI 계산
- 실패 케이스 분류
- memory write

## 5. 배포 관점 아키텍처

```text
edge/
 ├─ device-adapter
 ├─ site-cache
 └─ command-gateway

cloud/
 ├─ api-gateway
 ├─ ingestion-service
 ├─ state-translator
 ├─ planning-service
 ├─ policy-service
 ├─ execution-service
 ├─ evaluation-service
 ├─ memory-service
 ├─ observability-stack
 └─ dashboard-backend
```

## 6. 상태 저장소

- Time-series DB: raw telemetry, forecast, action result
- Relational DB: policy, site config, asset metadata, KPI snapshots
- Vector/Document Store: strategy memory, retrospectives, decision rationale
- Object Storage: simulation result, audit artifacts, model dumps

## 7. 권장 기술 예시

- Orchestration: LangGraph / AgentScope
- API: FastAPI
- Queue/Event: Kafka or Redis Streams
- Time-series: TimescaleDB / InfluxDB
- RDB: PostgreSQL
- Cache: Redis
- Optimization: Pyomo / OR-Tools / CVXPY
- Observability: OpenTelemetry + Prometheus + Grafana

## 8. 자율성 보장을 위한 구조적 장치

- Planner가 실행 순서를 동적으로 구성
- Memory에서 과거 전략을 불러와 재활용
- Critic이 반박하여 단일 전략 독주 방지
- Policy Engine이 자율성을 허용하되 위험은 제한
- Evaluator가 성과를 점수화하여 다음 전략에 반영

