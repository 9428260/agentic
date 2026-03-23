# Implementation Plan

## 1. 단계별 구현 로드맵

### Phase 0 — Foundation
- 도메인 모델 정의
- 데이터 스키마 정의
- 샘플 시계열 준비
- 시뮬레이터 연결
- 정책 엔진 기본 구현

### Phase 1 — MVP Autonomy Loop
- Ingestion
- State Translator
- Goal Interpreter
- Planner
- Policy Gate
- Executor
- Evaluator
- 기본 로그/메모리

### Phase 2 — Quant + Critic
- Optimizer Tool 연동
- 열화 비용 반영
- Critic Agent 추가
- 재계획 이벤트 처리

### Phase 3 — Real-world Hardening
- 외부 요금/날씨/DR 연결
- 데이터 품질 감시
- fallback 전략
- 운영자 승인 기능

### Phase 4 — Adaptive Intelligence
- strategy memory retrieval
- performance-based strategy ranking
- site-specific tuning
- multi-objective adaptive weighting

## 2. 바이브 코딩 우선순위

가장 먼저 구현할 파일 순서:
1. domain models
2. state translator
3. planner prompt + output schema
4. policy checker
5. executor mock
6. evaluator
7. simulator integration
8. memory loop

## 3. Definition of Done

### MVP Done
- 샘플 데이터 기준 end-to-end 1회 실행 가능
- 승인된 액션이 simulator에 반영됨
- KPI 계산 가능
- 의사결정 로그가 저장됨

### V1 Done
- 재계획 트리거 지원
- Critic 반박 반영
- 운영 정책 변경 반영 가능
- 실시간 API 경유 실행 가능

## 4. 주요 리스크와 대응

### 리스크: LLM 출력 불안정
대응:
- JSON schema validator
- strict tool-calling
- fallback planner

### 리스크: 과도한 자율 실행
대응:
- policy gate mandatory
- bounded action space
- approval threshold

### 리스크: 데이터 품질 이슈
대응:
- quality score
- safe mode
- sensor fallback

