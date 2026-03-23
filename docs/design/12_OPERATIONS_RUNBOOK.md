# Operations Runbook

## 1. 운영 모드

### Shadow Mode
추천만 생성, 실행하지 않음

### Approval Mode
추천 생성 후 승인받아 실행

### Bounded Autonomy Mode
허용 범위 내 자동 실행

### Full Autonomy Mode
정책 내 전면 자동 실행

## 2. 주요 알람

- policy violation spike
- execution failure
- telemetry delay
- sensor quality drop
- excessive replanning
- ESS health degradation

## 3. 장애 대응

### 데이터 수집 장애
- 최근 유효값 사용 범위 확인
- safe mode 전환
- 재수집 재시도

### 실행 장애
- 액션 재시도 횟수 제한
- 롤백 가능 여부 판단
- 운영자 알림

### 모델 이상 행동
- autonomy level 하향
- planner fallback 사용
- recent decisions diff 검토

## 4. 일일 운영 체크

- KPI 요약 확인
- 미승인 액션 잔존 여부
- 실패 액션 비율 확인
- 정책 경고 추세 확인

