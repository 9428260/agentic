# Decision Policy and Guardrails

## 1. 목적

높은 자율성을 유지하면서도 설비 보호, 경제성 보장, 운영 안정성을 확보하기 위한 정책 체계를 정의한다.

## 2. 정책 계층

### 2.1 Hard Constraints
절대 위반 불가
- ESS SOC min/max
- charge/discharge power max
- inverter/PCS limit
- reverse power upper bound
- contract power critical limit
- emergency stop state

### 2.2 Soft Constraints
위반은 가능하지만 페널티 부여
- 배터리 열화 비용 목표 상회
- 잦은 사이클링
- 과도한 계획 변경 빈도
- 운영자 선호 전략 회피

### 2.3 Approval Policies
조건부 인간 승인 필요
- 예상 손익 변동이 임계치 초과
- 신규 전략 유형 적용
- 다수 정책 충돌
- 데이터 신뢰도 낮음

## 3. 정책 평가 흐름

1. 구조 검증
2. 물리 제약 검증
3. 경제성 하한 검증
4. 리스크 검토
5. 승인 필요 여부 판정
6. 실행 가능 또는 거부 사유 반환

## 4. 대표 정책 규칙

### ESS Safety
- SOC는 10%~90% 범위 유지
- 한 주기 내 최대 ramp 제한
- 열화 모델 기준 cycle cost 반영

### Grid Safety
- 수전 피크는 계약전력 초과 금지
- 역전력은 허용치 이하

### Economic Sanity
- 기대 절감액이 열화비용보다 낮으면 reject 또는 warn
- 불확실성 높을 때는 기대효과에 haircut 적용

### Data Trust Policy
- quality score가 낮으면 보수 모드
- 특정 센서 결측 시 금지 액션 존재

## 5. 자율성과 제어의 균형

시스템은 가능한 한 많은 결정을 자율적으로 수행하지만, 아래 상황에서는 보수적으로 동작한다.
- 데이터 불확실성 높음
- 정책 충돌
- 과거 실패 패턴과 유사
- 설비 상태 경고

## 6. Policy 결과 포맷

```json
{
  "decision_id": "dec_001",
  "status": "approved_with_warning",
  "violations": [],
  "warnings": [
    "forecast uncertainty high",
    "expected value reduced by 20% risk haircut"
  ],
  "requires_human_approval": false
}
```

## 7. 운영 정책 변경 원칙

- 정책은 버전 관리한다.
- 변경 전후 영향 시뮬레이션을 남긴다.
- 중대한 변경은 승인 워크플로우를 거친다.

