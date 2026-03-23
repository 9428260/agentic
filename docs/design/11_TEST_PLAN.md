# Test Plan

## 1. 테스트 원칙

- 자율성 로직과 안전장치를 분리 검증
- 정상 케이스보다 실패/경계 상황을 더 많이 테스트
- LLM 출력은 스냅샷 테스트보다 계약 테스트 중심

## 2. 테스트 종류

### Unit Test
- tariff calculator
- degradation estimator
- policy rule validator
- state translator

### Integration Test
- planner → policy → executor 흐름
- optimizer tool 연동
- memory retrieval 적용

### Simulation Test
- TOU 정상일
- RTP 급등
- DR 발생
- PV 급변
- 센서 결측
- 역전력 임박

### Regression Test
- 과거 실패 케이스 재현
- 정책 변경 후 부작용 점검

## 3. 필수 테스트 시나리오

1. 낮은 SOC에서 과방전 액션 차단
2. PV 잉여 시 충전 전략 선택
3. 고가 시간대 피크 방전 성공
4. 데이터 품질 저하 시 safe mode 진입
5. Critic이 위험 플랜을 경고
6. Evaluator가 실패 원인을 기록

## 4. 테스트 통과 기준

- 정책 위반 액션 100% 차단
- 주요 시나리오에서 baseline 대비 개선
- JSON schema validation 통과율 99%+

