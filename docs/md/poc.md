# 핵심 구현 내용

## 1.1 에이전트 워크플로우 (Agent Workflow)

- 구현 기능: Planner-led Autonomous Multi-Agent Energy Platform 기반 상태 수집·해석·계획 생성·정책 검증·실행·평가·메모리 저장 파이프라인과, 이후 DeepAgents 기반 실행 그래프 추천 및 execution wave selection을 연결한 통합 실행
- 동작 원리:
  - 기본 파이프라인은 `ingest → translate → goal_interpreter → planner_graph → planner/critic/policy/executor/evaluator/memory` 순으로 실행
  - Planner는 상태, 외부 신호, 시나리오, 메모리 힌트를 바탕으로 실행 그래프를 생성
  - DeepAgents가 활성화되면 execution graph 추천과 execution wave 선택을 우선 시도하고, 실패 시 heuristic fallback으로 전환
  - 실행 단계에서는 DAG executor가 dependency를 해석하여 ready task를 병렬 수행
  - Critic과 Policy Agent가 실행 전 계획 리스크와 제약 조건을 검토하고, 필요 시 Human Interface Agent가 승인 맥락을 생성
  - 실행 이후 Evaluator가 KPI와 lessons learned를 산출하고, Memory Agent가 semantic memory와 전략 메모리에 반영
- 주요 기술: planner-led execution graph, DAG executor, DeepAgents runtime, Agent-to-Agent protocol, policy gating, semantic recall, dashboard stage logging

## 1.2 도구(Tool) 및 함수 연동

- 구현 기능: 부하/PV/순부하 상태 해석, ESS charge/discharge 계획 생성, 요금/날씨/DR 외부 신호 반영, 실행 전 정책 검증, DeepAgents 기반 tool choice, 실행 후 평가
- 동작 원리:
  - Goal Interpreter가 tariff/weather/DR 신호를 반영해 전략 초점과 urgency를 결정
  - PlannerService가 candidate plan과 execution graph를 생성
  - OptimizerTool이 charge/discharge/hold 후보 전략을 구성
  - CriticService가 degradation cost, peak reduction, data quality risk를 반영해 추천안을 재검토
  - Policy Agent는 `policy_with_preview` 또는 `policy_only` 경로로 실행 가능 여부를 판단
  - DeepAgents runtime은 execution wave마다 selected_agents, agent_profiles, tool_choice를 결정해 각 agent 실행 방식을 조정
  - Executor는 승인된 action만 실행하고, Evaluator는 cost saving, gap, lesson learned를 계산
- 주요 기술: OptimizerTool, CriticService, PolicyEngine, Executor/Evaluator, DeepAgents tool choice steering, Azure OpenAI planner/critic/deepagents, external connector integration

## 1.3 데이터 및 메모리 (Memory & Logging)

- 구현 기능: 전략 메모리, semantic recall 메모리, protocol log, evaluation/incident recall, timeline run 저장, dashboard 조회
- 동작 원리:
  - MemoryService는 계획/평가 결과에서 lesson을 추출하여 repository와 cache에 저장
  - 동시에 VectorMemoryService가 semantic embedding을 생성하고 Local/pgvector/Qdrant vector store에 upsert
  - SemanticRecallService는 protocol_message, evaluation, incident를 같은 벡터 인덱스에 적재
  - DeepAgents runtime은 현재 snapshot 기준 semantic recall 결과를 planner graph 추천과 execution wave 추천 payload에 포함
  - Dashboard는 timeline, KPI, protocol, semantic recall을 실시간 polling으로 조회
  - 저장소는 기본 file runtime이며, PostgreSQL/Redis 및 pgvector/Qdrant로 전환 가능
- 주요 기술: JSON/File runtime repository, PostgreSQL repository, VectorMemoryService, Azure embedding 우선 사용, pgvector/Qdrant compatible interface, append-only protocol/timeline logging

---

# 주요 문제 해결 및 기술 리서치

| 이슈 구분 | 문제 상황 및 원인 | 리서치 및 해결 과정 (Reference & Solution) |
|---|---|---|
| 워크플로우/자율성 | 초기 구조는 시나리오 기반 고정 workflow에 가까워 agentic autonomy가 부족했음 | 적용: planner가 execution graph를 생성하는 구조로 리팩터링하고, heuristic graph를 DAG dependency 기반으로 변경 |
| 실행 병렬성 | 독립 agent task도 직렬 실행되어 지연과 불필요한 대기가 발생 | 적용: DAG executor + `ThreadPoolExecutor` 기반 ready-task 병렬 실행 구조 도입 |
| 거버넌스/승인 | 계획 생성 후 실행까지의 이유와 승인 근거가 runtime에서 충분히 드러나지 않았음 | 적용: protocol message, critic review, policy approval request, human_interface approval brief를 연결해 explainable governance 경로 구현 |
| DeepAgents 실효성 | graph 추천만으로는 자율성이 제한적이고 실제 실행 제어가 부족했음 | 적용: execution wave selection, agent profile, tool choice steering까지 확장해 실행 순서와 방식에 DeepAgents가 개입하도록 구현 |
| 메모리 품질 | 최근 메모리와 단순 data_quality 기반 조회만으로는 유사 사례 회상이 어려웠음 | 적용: VectorMemoryService, SemanticRecallService를 도입해 strategy memory, protocol, evaluation, incident를 semantic retrieval 가능하게 구현 |
| LLM/임베딩 안정성 | Azure 연결 실패 시 planner/critic/embedding 경로가 전체 품질에 영향 | 적용: Azure OpenAI 우선 사용, 실패 시 heuristic planner/critic 및 deterministic embedding fallback 유지 |
| UI/가시성 | 타임라인이 길어질수록 최신 실행 상태가 보이지 않고 영문 문구가 섞여 시인성이 낮았음 | 적용: 최신 이벤트 상단 정렬, 한글 stage/status/title 변환, semantic recall 패널 추가 |

---

# 핵심 동작 검증

## [검증 시나리오 1: Planner-led execution graph + governance]

- 입력: `data/samples/site_001_ingest.json`, `scenario_id=tou_optimization` 또는 `dr_event_response`
- 에이전트 동작:
  1. State Translator가 telemetry/forecast를 기반으로 snapshot 생성
  2. Goal Interpreter가 tariff/weather/DR 신호를 반영해 objective 생성
  3. Planner가 execution graph를 생성하고, Critic이 추천안을 재검토
  4. Policy Gate가 승인/경고/거절을 판단
  5. Evaluator와 Memory가 결과를 KPI 및 lesson learned로 저장
- 실제 결과 요약:
  - planner graph validation 및 fallback 경로 단위 테스트 통과
  - dashboard/UI/API 흐름에서 end-to-end 완료 확인
  - protocol log와 semantic recall이 함께 저장됨
- 실제 응답/산출물 기준 예시:
  - `TimelineRun.execution_graph`
  - `protocol_messages`
  - dashboard timeline / KPI / semantic recall panel

## [검증 시나리오 2: DeepAgents runtime + 병렬 DAG executor]

- 입력: execution_graph 내 독립 root task, DeepAgents execution wave selection 활성화 조건
- 에이전트 동작:
  1. DAG executor가 dependency가 충족된 ready task를 수집
  2. DeepAgents runtime이 selected_agents, agent_profiles, tool_choice를 반환
  3. 선택된 task만 현재 wave에서 병렬 실행
  4. handler는 profile/tool_choice를 읽어 실행 모드를 조정
- 실제 결과 요약:
  - 독립 task 병렬 실행 unit test 통과
  - DeepAgents가 market_agent 우선 실행 및 `dispatch_bias` profile 지정 가능
  - Policy Agent가 `policy_only` tool choice에 따라 preview execution 없이 정책 평가만 수행하는 경로 검증
- 실제 응답/산출물 기준 예시:
  - `tests/unit/test_dag_executor.py`
  - `tests/unit/test_deepagents_dispatch.py`
  - `deepagents_dispatch` timeline event

## [검증 시나리오 3: Vector memory + semantic recall]

- 입력: strategy memory, protocol_message, evaluation, incident sample records
- 에이전트 동작:
  1. MemoryService가 lesson learned를 vector memory에 upsert
  2. SemanticRecallService가 protocol/evaluation/incident를 semantic index에 적재
  3. DeepAgents runtime이 snapshot 기준 semantic recall을 planner/wave payload에 포함
  4. Dashboard가 semantic recall hit를 실행 근거로 표시
- 실제 결과 요약:
  - Local vector store 기준 semantic retrieval 테스트 통과
  - MemoryService가 cache fallback보다 vector recall을 우선 사용하는 경로 확인
  - protocol/evaluation/incident recall이 UI와 runtime payload에 반영됨
- 실제 응답/산출물 기준 예시:
  - `tests/unit/test_vector_memory.py`
  - `tests/unit/test_semantic_recall.py`
  - dashboard `semantic_recall` panel
