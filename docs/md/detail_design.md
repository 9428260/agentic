# Agent 페르소나 및 시스템 프롬프트 (Identity)

| 항목 | 정의 내용 |
|---|---|
| Agent 이름 | Goal Interpreter, Planner Agent, Critic Agent, Policy Agent, Executor Agent, Evaluator Agent, Memory Agent, DeepAgents Runtime |
| 주요 역할 | 전력 수요·PV·순부하 상태를 해석하고, 이를 기반으로 ESS 운전, P2P 거래, DR 대응, 정책 검증, 실행 승인, 평가, 메모리 저장까지 연결하는 멀티에이전트 운영 시스템 |
| 핵심 목표 | 실행 가능한 계획 생성, 정책 위반 방지, semantic recall 기반 유사 사례 재활용, KPI 기반 운영 효과 검증 |
| 톤앤매너 | 규칙 기반·운영 지향·보수적 판단 중심. 설명형 출력보다 구조화된 결과와 실행 가능한 결정 우선 |
| 제약 사항 | 정책 위반 액션 승인 금지, ESS/거래/DR 제약 초과 금지, graph validation 실패 시 fallback 적용, 병렬 계층에서 안전 모드 우선 |

시스템 프롬프트 관점에서 보면 각 에이전트는 “자유 대화형 비서”가 아니라 “역할이 고정된 운영 에이전트”에 가깝습니다. 예를 들어 Planner는 실행 그래프를 구성하고, Critic은 계획의 위험과 대안을 검토하며, Policy Agent는 실행 가능성을 판단하고, Memory Agent는 운영 이력을 semantic recall 가능한 형태로 저장합니다. DeepAgents Runtime은 이들 사이의 실행 순서, 실행 wave, tool choice를 조정하는 상위 오케스트레이터 역할을 수행합니다.

---

# 워크플로우 및 오케스트레이션 (Workflow & Logic)

## 2.1 처리 로직

- Step 1 (Input Analysis): ingest 샘플 또는 API 입력에서 telemetry, forecast, asset, objective weight를 읽고 snapshot 생성 범위를 결정한다.
- Step 2 (Tool Selection): Goal Interpreter가 외부 tariff/weather/DR 신호를 반영하고, Planner가 execution graph를 생성한다. DeepAgents가 활성화되면 graph 추천과 execution wave selection, tool choice를 우선 수행한다.
- Step 3 (Execution & Response): DAG executor가 dependency를 만족한 agent를 병렬 실행하고, Policy/Critic/Memory/Recall을 반영한 뒤, 실행 결과를 KPI, protocol log, semantic recall, dashboard 기록으로 저장한다.

## 2.2 상태 관리

- 상태 정의: `TimelineRun`, `ExecutionGraph`, `AgentTask`, `AgentProtocolMessage`, `StateSnapshot`, `ObjectiveContext`, `PlanResponse`, `EvaluationRecord` 등을 사용한다.
- Planner 흐름: `ingest → translate → goal_interpreter → planner_graph`
- 실행 흐름: `execution_graph.tasks`를 dependency 기반으로 해석하여 `planner / optimizer / critic / policy / executor / evaluator / memory` 등을 수행
- 조건 분기:
  - LLM/DeepAgents graph가 유효하지 않으면 heuristic fallback graph 사용
  - policy 결과가 rejected이면 execution 차단
  - execution 결과가 없으면 evaluator skip
  - embedding/vector backend 실패 시 fallback 경로 사용
- 거버넌스 흐름: `planner → critic → policy → human_interface(optional) → executor`
- 메모리/회고 흐름: `executor → evaluator → memory`, 그리고 protocol/evaluation/incident를 semantic recall index에 추가
- 후속 파이프라인: Dashboard는 timeline, KPI, protocol log, semantic recall을 polling 기반으로 조회

---

# 도구(Tools) 및 함수 명세 (Capability)

| 도구명 (Function Name) | 기능 설명 (Description) | 입력 파라미터 (Input Schema) | 출력 데이터 (Output) |
|---|---|---|---|
| `execute_demo_run` | 전체 데모 실행 파이프라인 수행 | `run_id`, `DemoRunRequest` | 완료된 `TimelineRun` 상태 |
| `PlannerService.build_execution_graph` | 상태/시나리오/메모리 기반 실행 그래프 생성 | `snapshot`, `objective`, `scenario`, `memory_hints`, `protocol_messages` | `ExecutionGraph` |
| `PlannerService.create_plan` | ESS/비용 최적화 기반 후보 계획 생성 | `snapshot`, `objective`, `bundle`, `memory_hints`, `trigger?` | `PlanResponse` |
| `CriticService.review` | 계획 리스크 검토 및 추천안 재선정 | `PlanResponse` | `PlanCriticResponse` |
| `PolicyEngine.evaluate` | 제약 조건 및 운영 모드 기준 실행 가능성 판단 | `PlanResponse`, `SiteIngestRequest` | `DecisionPolicyResult` |
| `ExecutorService.execute` | 승인된 action 실행 결과 생성 | `PlanResponse`, `actions`, `bundle` | `ActionExecutionResponse` |
| `EvaluatorService.evaluate` | 실행 결과 KPI와 lesson learned 계산 | `PlanResponse`, `ActionExecutionResponse` | `EvaluationRecord` |
| `VectorMemoryService.upsert_memory` | 텍스트와 payload를 vector store에 저장 | `item_id`, `text`, `payload` | 없음 |
| `VectorMemoryService.search` | semantic retrieval 수행 | `query_text`, `limit`, `filters?` | recall result list |
| `SemanticRecallService.index_protocol_message` | protocol log를 semantic recall index에 저장 | `AgentProtocolMessage`, `site_id?` | 없음 |
| `SemanticRecallService.index_evaluation` | evaluation을 semantic recall index에 저장 | `EvaluationRecord`, `site_id`, `strategy?` | 없음 |
| `SemanticRecallService.index_incident` | incident를 semantic recall index에 저장 | `IncidentRecord` | 없음 |
| `DeepAgentsPlannerRuntime.recommend_execution_graph` | DeepAgents 기반 graph 추천 | `snapshot`, `objective`, `scenario`, `memory_hints`, `draft_tasks`, `protocol_messages?` | graph recommendation JSON |
| `DeepAgentsPlannerRuntime.recommend_execution_wave` | ready task 중 현재 실행할 wave 선택 | `snapshot`, `objective`, `scenario`, `ready_tasks`, `protocol_messages?` | wave recommendation JSON |

---

# 지식 베이스 및 메모리 전략 (Context & Memory)

## 4.1 RAG (검색 증강 생성) 전략

- 참조 데이터 소스: strategy memory, protocol message, evaluation record, incident record, runtime timeline, semantic recall index
- 청킹(Chunking) 방식: 현재는 문서형 chunking보다 이벤트/기록 단위 semantic object indexing 방식 사용
- 임베딩 모델: Azure OpenAI embedding 우선 사용, 실패 시 deterministic fallback embedding 사용
- Vector DB:
  - 기본: Local in-memory vector store
  - 확장: pgvector, Qdrant

현재 시스템은 전형적인 문서형 RAG보다, “운영 이력 중심 semantic recall 아키텍처”에 가깝습니다. 즉 장문의 문서를 검색하는 것이 아니라, 이전 실행 결과·정책 위반·평가 lesson·protocol handoff를 벡터 인덱싱하여 유사 상황을 회상하는 구조입니다.

## 4.2 대화 메모리 (Conversation History)

- 메모리 유형: 대화 메모리보다 실행 단위 상태 메모리, 전략 메모리, semantic recall 메모리를 사용
- 저장 전략:
  - repository에 strategy memory 저장
  - cache에 recent memory 저장
  - vector store에 memory/protocol/evaluation/incident semantic index 저장
  - dashboard runtime에 timeline/protocol/KPI 저장
- 초기화 기준: 실행 run 단위로 새로운 상태를 만들되, 과거 memory와 semantic recall은 재사용

---

# 핵심 에이전트 기술 스택

| 구분 | 선정 전략/기술 | 선정 사유 (논리적 근거) |
|---|---|---|
| LLM Model | Azure OpenAI 기반 planner/critic/deepagents/embedding 경로 + heuristic fallback | 운영 파이프라인에서 안정성과 재현성이 중요하므로 Azure를 우선 사용하되, 실패 시 fallback이 필요 |
| Agent Framework | Planner-led execution graph + DeepAgents runtime + DAG executor | 상태 기반 실행 그래프, 병렬 실행, agent profile/tool choice steering이 필요해 현재 구조가 적합 |
| Prompt Strategy | Role-based prompt + rule-based validation + tool-choice steering | 각 에이전트 역할이 분명하고, 실제 실행은 규칙 기반 검증이 필요하므로 자유 추론보다 역할 고정형 프롬프트와 규칙 결합 방식이 적합 |
| Output Parsing | Structured Pydantic model/JSON 중심 | 실행 단계, dashboard, recall, protocol과 연동하려면 자연어보다 구조화 출력이 필수 |
| Monitoring | timeline event, protocol log, evaluation record, semantic recall, dashboard UI | 계획, 실행, 평가, recall, approval 흐름의 추적 포인트가 다르기 때문에 다층 로깅 구조가 운영과 디버깅에 유리 |
