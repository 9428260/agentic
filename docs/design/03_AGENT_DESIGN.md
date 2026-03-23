# Agent Design

## 1. 에이전트 구성 원칙

이 시스템의 에이전트는 단순 역할 분담이 아니라, **목표 달성에 필요한 사고 기능을 분산 구현하는 구조**다. 각 에이전트는 독립적으로 판단할 수 있어야 하지만, 서로의 출력을 비판하고 교정할 수 있어야 한다.

## 2. 핵심 에이전트

### 2.1 Goal Interpreter Agent
**목적**
- 사업 목표를 현재 운영 목적 함수로 변환

**입력**
- 운영 정책
- 요금제
- KPI 가중치
- 현재/예측 상태

**출력**
- objective_weights
- urgency_level
- preferred_horizon
- strategy_focus

### 2.2 Planner Agent
**목적**
- 이번 주기의 실행 계획 초안 생성

**책임**
- 어떤 도구/에이전트를 부를지 결정
- 단일 행동이 아닌 계획 세트 생성
- 계획별 기대효과 기술

### 2.3 Optimizer Agent
**목적**
- 정량적으로 가장 유리한 액션 후보 계산

**책임**
- charge/discharge schedule 산출
- load shifting 후보 계산
- PV curtailment 최소화
- tariff-aware cost minimization

### 2.4 Critic Agent
**목적**
- 계획의 맹점을 찾아 반박

**질문 예시**
- PV 예측이 틀릴 경우 손실은?
- 열화 비용을 반영하면 여전히 이득인가?
- 실행 실패 확률이 높은가?
- 더 안전한 대안이 있는가?

### 2.5 Policy Agent
**목적**
- 실행 가능 여부 및 정책 적합성 검증

**검사 항목**
- ESS SOC 범위
- 최대 전력 제한
- 계약전력 위반 위험
- 역전력 제한
- DR 준수 요건
- 경제성 하한

### 2.6 Executor Agent
**목적**
- 승인된 액션을 현장 명령으로 변환 및 실행

### 2.7 Evaluator Agent
**목적**
- 결과를 KPI 기준으로 평가
- 실제 결과와 기대 결과 차이 분석

### 2.8 Memory Agent
**목적**
- 유사 상황 전략 검색
- 성공/실패 패턴 저장

## 3. 선택형 에이전트

### 3.1 Forecast Auditor Agent
예측값의 품질과 불확실성을 검토

### 3.2 Market Agent
시장가격 기반 입찰/거래 전략 검토

### 3.3 Carbon Agent
탄소집약도 기반 제어 목표를 추가

### 3.4 Human Interface Agent
운영자에게 요약 설명 및 승인 요청 생성

## 4. 자율성 설계 핵심

### 4.1 고정 워크플로우가 아닌 동적 계획
Planner는 항상 같은 순서를 따르지 않는다. 예를 들어:
- 데이터 품질이 낮으면 Optimizer보다 Risk/Policy를 먼저 강화
- DR 상황이면 Goal 재해석을 우선
- 가격 급등이면 즉시 재계획

### 4.2 도구 선택 자율성
Planner는 상황에 따라 필요한 툴만 호출한다.

### 4.3 자기반성 루프
- 예상 절감액과 실제 절감액 비교
- 계획 실패 원인 저장
- 다음 유사 상황에서 전략 우선순위 조정

## 5. 공통 에이전트 출력 스키마

```json
{
  "agent_name": "planner",
  "decision_id": "dec_20260323_001",
  "summary": "고가 시간대 대비를 위해 오전 충전 후 오후 방전 전략 채택",
  "assumptions": ["14:00~17:00 가격 고가 지속", "PV 잉여 12:00~14:00 발생"],
  "actions": [
    {
      "type": "ess_charge",
      "start": "2026-03-23T10:00:00",
      "end": "2026-03-23T12:00:00",
      "target_kw": 40
    }
  ],
  "expected_effect": {
    "cost_saving_krw": 32000,
    "peak_reduction_kw": 18
  },
  "risk_flags": ["forecast_uncertainty_medium"],
  "confidence": 0.78
}
```

## 6. 에이전트 간 프로토콜

- Planner → Optimizer: 후보 전략 전달
- Optimizer → Critic: 수치 결과 전달
- Critic → Planner: 반박 및 대안
- Planner → Policy: 최종 후보 제출
- Policy → Executor: 승인된 액션만 전달
- Executor → Evaluator: 실행 결과 전달
- Evaluator → Memory: 회고 기록 저장

## 7. 권장 프롬프트 스타일

- 역할 고정 + 목표 명시 + 금지사항 포함
- 숫자와 제약을 우선 고려
- 추정일 경우 confidence와 가정 명시
- 행동은 구조화된 JSON으로 출력

