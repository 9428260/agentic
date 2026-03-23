# Agentic Energy AI

`docs/design` 문서를 기준으로 구현한 MVP 자율 에너지 최적화 시스템이다.

## 포함 범위

- FastAPI 기반 내부 API
- 운영 모드(`shadow` / `approval` / `bounded_autonomy` / `full_autonomy`)
- 상태 수집/해석
- Goal Interpreter / Planner / Optimizer / Critic
- Policy Gate / Executor Mock / Evaluator
- 파일 기반 런타임 저장소와 간단한 전략 메모리
- 샘플 데이터와 기본 테스트
- planner / executor / evaluator worker
- dashboard backend 요약 API
- degradation estimator와 simulation 테스트
- tariff / weather / DR connector 샘플 연동
- file / postgres 저장소, memory / redis 캐시 전환 구조
- local / pgvector / Qdrant 벡터 메모리 검색 구조
- Azure OpenAI planner/critic 연동 경로와 OpenWeather 실시간 fallback 지원

## 실행

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn apps.api.main:app --reload --port 8080
```

`PostgreSQL/Redis` 어댑터를 쓰려면 `pip install -e ".[dev,storage]"` 후 `.env`에서 `STORAGE_BACKEND=postgres`, `CACHE_BACKEND=redis`를 설정하면 됩니다. 벡터 메모리까지 붙이려면 `pip install -e ".[dev,storage,vector]"` 후 `VECTOR_BACKEND=pgvector` 또는 `VECTOR_BACKEND=qdrant`를 설정하면 됩니다. 임베딩은 기본적으로 Azure OpenAI를 우선 사용하며, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`가 설정되지 않았을 때만 로컬 deterministic fallback으로 내려갑니다. PostgreSQL 초기 스키마는 [infra/sql/init_postgres.sql](/Users/a09206/work/agentic/infra/sql/init_postgres.sql)에 있습니다.

Azure OpenAI와 OpenWeather 설정은 [.env.example](/Users/a09206/work/agentic/.env.example) 키 이름을 따릅니다. 런타임에서는 Azure OpenAI 호출 실패 시 휴리스틱 planner/critic로, OpenWeather 호출 실패 시 샘플 날씨 데이터로 자동 fallback 합니다.

워커는 다음처럼 개별 실행할 수 있습니다.

```bash
python -m apps.planner_worker.main --sample data/samples/site_001_ingest.json
python -m apps.executor_worker.main --decision-id <decision_id> --force-execute
python -m apps.evaluator_worker.main --decision-id <decision_id>
uvicorn apps.dashboard_backend.main:app --reload --port 8090
```

대시보드 UI는 아래처럼 실행하면 됩니다.

```bash
uvicorn apps.dashboard_backend.main:app --reload --port 8090
```

브라우저에서 `http://127.0.0.1:8090`에 접속한 뒤 `데모 실행` 버튼을 누르면 sample ingest부터 evaluation까지의 Agent 실행 흐름이 `Execution Timeline`으로 표시되고, 완료 시 KPI 요약이 우측 패널에 표시됩니다.

## 주요 엔드포인트

- `POST /v1/state/ingest`
- `POST /v1/state/translate?site_id=site_001`
- `POST /v1/plan`
- `POST /v1/plan/{decision_id}/criticize`
- `POST /v1/plan/{decision_id}/policy-check`
- `POST /v1/actions/execute`
- `POST /v1/evaluations`
- `GET /v1/kpi/summary`
- `GET /v1/dashboard/summary`
- `GET /v1/incidents`
- `POST /v1/replan`

## 현재 계획 생성 방식

- Optimizer가 `price_arbitrage`, `charge_then_peak_shave`, `safe_hold` 후보를 생성
- Critic이 열화비용과 리스크를 반영해 추천 플랜을 재선정
- Tariff/Weather/DR connector 신호가 Goal Interpreter와 Planner의 전략 포커스에 반영
- Azure OpenAI가 설정되면 planner/critic 추천에 추가 반영
- 전략 메모리는 semantic retrieval을 우선 사용하고, 벡터 저장소가 없으면 최근 메모리 fallback을 사용
- protocol / evaluation / incident도 semantic recall 인덱스로 적재되어 deepagents runtime이 관련 사례를 참조할 수 있음
- Policy Gate가 운영 모드와 안전 제약을 반영해 승인 여부를 결정

## 샘플 데이터

- [data/samples/site_001_ingest.json](/Users/a09206/work/agentic/data/samples/site_001_ingest.json)
