# 주요 문제 해결 및 기술 리서치 (테스트 단계)

테스트 과정에서 발견된 엣지 케이스와 운영 병목을 해결하기 위해 리서치하고 적용한 방법을 정리합니다.

---

## 1. LLM 의사결정 품질 평가 및 개선

| 항목 | 내용 |
|---|---|
| 평가 대상 기능 | PlannerService execution graph 생성, Critic review, DeepAgents execution wave selection, tool choice steering, Azure embedding 기반 semantic recall |
| 평가 방식 | 단위 테스트, 통합 테스트, timeline/protocol log, semantic recall hit, fallback 발생 여부, 정책 검증 통과 여부 기준 점검 |
| 초기 관찰 결과 | 초기에는 planner 중심의 LLM 추천만 존재했고, 실행 그래프 fallback은 선형 chain에 가까워 agentic autonomy가 제한적이었음 |
| 문제 원인 | workflow 계층이 고정된 stage 의미를 강하게 갖고 있었고, protocol/메모리/실행 선택이 runtime에서 충분히 활용되지 않았음 |
| 개선 조치 | planner를 LLM-first + heuristic fallback 구조로 변경, DeepAgents execution graph 추천 추가, execution wave selection 추가, tool_choice 및 agent_profile 기반 실행 방식 제어 도입 |
| 개선 후 결과 | Forecast/Plan/Critic/Policy/Memory/Dispatch 경로가 동일한 planner-led multi-agent 정책 하에서 동작하도록 현행화 완료 |
| 비고 | Azure OpenAI 실패 시 heuristic planner/critic/fallback graph를 유지하여 안정성 확보 |

---

## 2. 성능 및 비용 최적화

| 항목 | 내용 |
|---|---|
| 기존 병목 | 독립 agent task도 순차 실행되어 전체 파이프라인 대기 시간이 증가 |
| 개선 전략 | execution_graph를 병렬 실행 가능한 DAG executor로 확장 |
| 적용 기술 | `ThreadPoolExecutor`, dependency 기반 ready-task batch 실행, thread-safe timeline/protocol 기록, future 완료 단위 병합 |
| 개선 결과 | 독립 root task가 병렬 실행되며, 병렬성 테스트를 통해 join task가 선행 task 완료 후 시작됨을 검증 |
| 추가 병목 | 최신 이벤트가 아래에 누적되어 타임라인 시인성이 떨어지고 운영자가 현재 실행 상태를 즉시 파악하기 어려웠음 |
| 개선 전략 | 타임라인 최신순 정렬, 최신 실행 항목 상단 표시, Semantic Recall 패널 분리 |
| 적용 결과 | 운영 편의성 및 실행 상태 파악 속도 향상 |

---

## 3. 예외 처리 및 가드레일

| 항목 | 내용 |
|---|---|
| 차단 대상 | 잘못된 LLM execution graph, 순환 dependency, dependency 누락, policy preview 경로의 불완전 실행, embedding 실패, 벡터 저장소 미연결 |
| 탐지 방식 | graph validation, dependency 검증, protocol message 유효성 확인, vector backend fallback, policy gate 결과 기록 |
| 초기 문제 | LLM이 비정상 task 순서를 반환하거나 필수 stage가 빠진 경우 잘못된 실행 그래프가 만들어질 가능성이 있었음 |
| 대응 로직 | `_is_valid_execution_graph()` 도입, 필수 agent 존재 확인, invalid graph 시 heuristic fallback, protocol payload 미존재 시 task output fallback 유지 |
| 테스트 결과 | invalid graph 입력 시 fallback graph 사용, valid graph 입력 시 dependency가 반영된 graph 채택 확인 |
| 추가 가드레일 | Azure embedding 실패 시 deterministic embedding fallback, DeepAgents 미활성 또는 응답 부적합 시 전체 ready task 실행 fallback 유지 |

---

## 4. 데이터/시계열 처리 이슈 해결

| 항목 | 내용 |
|---|---|
| 발견된 문제 | 현재 구현에서는 시계열 merge 자체보다 예측 품질, 외부 신호, semantic recall을 runtime 판단에 일관되게 반영하는 문제가 더 중요하게 드러남 |
| 증상 | forecast, DR, tariff, weather 신호가 planner/critic/tool choice에 부분적으로만 반영될 수 있었음 |
| 원인 분석 | 외부 신호는 존재했지만, protocol handoff와 semantic recall을 통해 planner/deepagents runtime에 일관되게 전달되는 경로가 약했음 |
| 개선 방향 | external signals, protocol history, semantic recall을 DeepAgents runtime payload에 함께 반영 |
| 현재 상태 | snapshot 기반 semantic recall, protocol/evaluation/incident indexing, deepagents payload 반영까지 구현 완료 |

---

## 5. UI/가시성 문제 해결

| 항목 | 내용 |
|---|---|
| 발견된 문제 | 타임라인이 길어질수록 최신 실행 상태가 아래로 밀려 시인성이 떨어짐. 영문 stage/status/title이 섞여 운영 화면 일관성이 낮았음 |
| 원인 분석 | 이벤트가 생성 순서대로 아래 누적되고, dashboard 렌더링 시 별도 정렬/번역 계층이 없었음 |
| 개선 조치 | 타임라인을 최신순으로 정렬, 실행 중/최신 항목을 상단에 표시, stage/status/artifact type 번역 맵 적용, workflow 이벤트 title/detail 한글화 |
| 추가 개선 | Semantic Recall 패널 추가, KPI 아래 유사 사례 표시, protocol/evaluation/incident recall을 UI에서 직접 확인 가능하게 구성 |
| 개선 후 결과 | Dashboard가 단순 로그 뷰를 넘어 운영 타임라인 + 근거 UI로 동작하도록 개선 |

---

## 6. Vector Memory 및 Semantic Recall 적용

| 항목 | 내용 |
|---|---|
| 발견된 문제 | 기존 MemoryService는 최근 메모리와 data_quality 조건만 확인하여 실제 유사 사례 회상이 어려웠음 |
| 원인 분석 | lesson 저장은 있었지만 semantic retrieval 계층이 없어 “비슷한 상황”을 찾을 수 없었음 |
| 개선 조치 | `VectorMemoryService`, `EmbeddingService`, `VectorStore` 계층 추가 |
| 적용 기술 | LocalVectorStore, PgvectorVectorStore, QdrantVectorStore, AzureEmbeddingService, deterministic fallback embedding |
| 추가 확장 | strategy memory뿐 아니라 protocol_message, evaluation, incident까지 semantic recall 인덱싱 |
| 개선 후 결과 | planner/deepagents runtime이 memory_context와 semantic recall을 함께 사용 가능, UI에서도 유사 사례 확인 가능 |

---

## 7. 기타 문제 해결 사례

- planner fallback graph를 선형 chain에서 실제 DAG dependency 구조로 변경
- execution_graph를 병렬 실행 가능한 DAG executor로 확장
- DeepAgents를 graph recommendation 단계에서 execution wave selection 단계까지 확장
- agent profile 기반 실행 스타일 제어 추가
- tool_choice 기반으로 planner/critic/policy/memory 동작 분기 구현
- protocol/evaluation/incident를 semantic recall index로 적재
- embedding 경로를 Azure 우선 사용으로 정리하고 fallback 경로를 유지
- dashboard에 Semantic Recall 패널 추가
- 타임라인 최신순 정렬 및 전반적 한글화 적용

---

## 8. 테스트 자산 및 검증 범위

- 단위 테스트:
  - execution graph validation
  - DAG 병렬 실행
  - DeepAgents dispatch 및 tool choice
  - vector memory retrieval
  - semantic recall indexing
- 통합 테스트:
  - dashboard demo run polling
  - timeline / protocol / KPI / semantic recall 조회
  - API 기반 end-to-end 흐름
- 검증 기준:
  - fallback 존재 여부
  - invalid graph 차단 여부
  - policy/evaluation/memory loop 정상 기록 여부
  - UI에서 timeline과 recall이 조회 가능한지 여부
