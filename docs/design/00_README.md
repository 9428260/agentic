# Agentic AI Energy Optimization System Docs

이 문서 묶음은 **전기료 절감**, **태양광 투자 회수율 증가**, **ESS 활용률 증대**를 목표로 하는 **자율성 최우선 Agentic AI 시스템**을 빠르게 구현하기 위한 바이브 코딩용 문서 세트입니다.

## 문서 구성

- `01_PRD.md` : 제품 요구사항 문서
- `02_SYSTEM_ARCHITECTURE.md` : 전체 시스템 아키텍처
- `03_AGENT_DESIGN.md` : 에이전트 역할, 책임, 자율성 설계
- `04_DATA_MODEL_AND_CONTRACTS.md` : 데이터 모델, 이벤트, API 계약
- `05_DECISION_POLICY_AND_GUARDRAILS.md` : 정책, 제약, 승인, 안전장치
- `06_KPI_AND_EVALUATION.md` : KPI, 오프라인/온라인 평가
- `07_REPOSITORY_STRUCTURE.md` : 실행 가능한 폴더 구조
- `08_IMPLEMENTATION_PLAN.md` : 구현 단계, 우선순위, 마일스톤
- `09_API_SPEC.md` : 내부 서비스 API 초안
- `10_PROMPTS_AND_AGENT_MEMORY.md` : 프롬프트, 메모리, 반성 루프
- `11_TEST_PLAN.md` : 테스트 전략
- `12_OPERATIONS_RUNBOOK.md` : 운영, 장애 대응, 관측성
- `13_BACKLOG_AND_USER_STORIES.md` : 초기 백로그와 사용자 스토리
- `14_ENV_AND_CONFIG_TEMPLATE.md` : 환경변수 및 설정 템플릿

## 구현 철학

이 시스템은 시나리오 기반 고정 워크플로우보다, **환경을 관찰하고 목표를 해석하며 스스로 실행계획을 만들고 수정하는 자율 에이전트 구조**를 우선합니다.

핵심 원칙은 다음과 같습니다.

1. **Goal-driven**: 목표 달성 중심으로 행동
2. **Plan-Act-Reflect**: 계획-실행-평가-재계획 루프 내장
3. **Constraint-aware**: 요금제, 설비 한계, 정책 제약을 항상 고려
4. **Evidence-based**: 모든 주요 의사결정은 근거 데이터와 함께 기록
5. **Safe autonomy**: 자율성은 높게, 위험은 제어 가능하게 설계

## 추천 시작 순서

1. `01_PRD.md`
2. `02_SYSTEM_ARCHITECTURE.md`
3. `03_AGENT_DESIGN.md`
4. `04_DATA_MODEL_AND_CONTRACTS.md`
5. `07_REPOSITORY_STRUCTURE.md`
6. `08_IMPLEMENTATION_PLAN.md`

## 바이브 코딩 시 바로 필요한 최소 구현 범위

- 실시간 상태 수집
- State Translator
- Goal/Policy 해석 에이전트
- Planner + Optimizer + Critic 에이전트
- ESS/태양광/부하 제어 액션 실행기
- KPI 평가기
- 로그/메모리/재계획 루프

