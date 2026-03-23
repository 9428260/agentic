# Repository Structure

```text
agentic-energy-ai/
├─ apps/
│  ├─ api/
│  │  ├─ main.py
│  │  ├─ routers/
│  │  └─ schemas/
│  ├─ planner_worker/
│  ├─ executor_worker/
│  ├─ evaluator_worker/
│  └─ dashboard_backend/
├─ packages/
│  ├─ agents/
│  │  ├─ goal_interpreter/
│  │  ├─ planner/
│  │  ├─ optimizer/
│  │  ├─ critic/
│  │  ├─ policy/
│  │  ├─ executor/
│  │  ├─ evaluator/
│  │  └─ memory/
│  ├─ domain/
│  │  ├─ models/
│  │  ├─ value_objects/
│  │  └─ services/
│  ├─ tools/
│  │  ├─ forecast_tool/
│  │  ├─ tariff_tool/
│  │  ├─ optimizer_tool/
│  │  ├─ simulator_tool/
│  │  ├─ degradation_tool/
│  │  └─ policy_tool/
│  ├─ connectors/
│  │  ├─ scada/
│  │  ├─ ems/
│  │  ├─ weather/
│  │  ├─ market/
│  │  └─ tariff/
│  ├─ memory/
│  ├─ observability/
│  └─ common/
├─ configs/
│  ├─ sites/
│  ├─ policies/
│  ├─ prompts/
│  └─ experiments/
├─ data/
│  ├─ samples/
│  ├─ fixtures/
│  └─ backtest/
├─ infra/
│  ├─ docker/
│  ├─ k8s/
│  ├─ terraform/
│  └─ monitoring/
├─ tests/
│  ├─ unit/
│  ├─ integration/
│  ├─ simulation/
│  ├─ policy/
│  └─ regression/
├─ notebooks/
├─ docs/
└─ Makefile
```

## 패키지 역할

### packages/agents
에이전트별 reasoning과 툴 사용 로직

### packages/domain
에너지 도메인 규칙과 핵심 모델

### packages/tools
에이전트가 호출하는 기능 모듈

### packages/connectors
외부 시스템/센서/시장/요금 연동

### packages/memory
전략 메모리 저장/검색

## 추천 개발 원칙

- 에이전트와 도메인 모델을 분리
- 툴은 순수 함수처럼 테스트 가능하게 유지
- 액션 전송 전 policy validator를 공통 필터로 둠
- prompts는 코드와 분리해 버전 관리

