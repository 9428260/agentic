# KPI and Evaluation

## 1. KPI 체계

### 1.1 북극성 지표
- 총 에너지 비용 절감률
- PV 투자 회수기간 단축률
- ESS 가치 실현률

### 1.2 운영 KPI
- grid import cost 감소액
- peak shaving rate
- PV self-consumption ratio
- PV curtailment reduction
- ESS utilization rate
- ESS realized spread value
- DR reward capture rate
- automation execution ratio
- replanning success rate

### 1.3 안전 KPI
- policy violation count
- unsafe action blocked count
- execution rollback count
- asset stress alert count

## 2. KPI 정의 예시

### 전기요금 절감률
```text
(기준비용 - 실제비용) / 기준비용
```

### PV 투자 회수기간 단축률
```text
(기준 회수기간 - 개선 후 회수기간) / 기준 회수기간
```

### ESS 활용률
```text
실제 사용 throughput / 가용 throughput
```

### ESS 순가치
```text
(방전가치 + 피크저감가치 + DR기여가치) - 열화비용 - 충전비용
```

## 3. 평가 레벨

### 3.1 오프라인 백테스트
- 과거 시계열 replay
- 정책/전략 비교
- counterfactual baseline 비교

### 3.2 시뮬레이션 평가
- 정상일 / 급변일 / DR / 센서 이상 / 역전력 임박 등 평가

### 3.3 온라인 운영 평가
- shadow mode
- human-approved mode
- bounded autonomy mode
- full autonomy mode

## 4. Baseline 비교 대상

- rule-based scheduler
- fixed TOU optimizer
- no-ESS baseline
- no-agent baseline

## 5. 반성 루프 질문

- 예상과 실제 차이는 왜 발생했는가?
- 어떤 가정이 틀렸는가?
- Critic 경고는 적중했는가?
- 다음에는 어떤 전략을 재사용/회피해야 하는가?

## 6. 평가 리포트 예시 항목

- 기간
- 총 절감액
- ESS 순가치
- 피크 감소량
- PV 자가소비 증가량
- 실패 액션 수
- 주요 실패 원인 Top 5
- 추천 정책 수정사항

