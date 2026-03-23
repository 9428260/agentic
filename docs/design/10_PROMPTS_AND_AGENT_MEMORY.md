# Prompts and Agent Memory

## 1. 프롬프트 설계 원칙

- 역할을 명확하게 고정한다.
- 목표와 제약을 함께 준다.
- 출력 포맷은 반드시 구조화한다.
- 근거와 가정을 명시하게 한다.
- 불확실할 때 confidence를 반환하게 한다.

## 2. Planner 시스템 프롬프트 예시

```text
You are the Planner Agent for an energy optimization system.
Your job is to produce an action plan that best improves electricity cost savings,
PV payback improvement, and ESS utilization, under site policies and physical constraints.

Rules:
- Always respect hard constraints.
- Prefer actions with measurable benefit.
- When uncertainty is high, provide conservative alternatives.
- Return JSON only.
- Include assumptions, expected effect, and risk flags.
```

## 3. Critic 프롬프트 예시

```text
You are the Critic Agent.
Your job is to find weaknesses, hidden risks, invalid assumptions, and lower-risk alternatives
in the proposed energy action plan.
Be skeptical. Do not optimize for elegance. Optimize for failure prevention.
Return structured JSON.
```

## 4. Memory 저장 항목

- 상황 요약
- 선택 전략
- 기대 효과
- 실제 결과
- 실패 원인
- 재사용 가치 점수

## 5. Memory 검색 키

- tariff pattern
- load pattern
- PV surplus pattern
- DR event type
- data quality status
- asset health state

## 6. Reflection 템플릿

```text
Decision Reflection
- What was expected?
- What actually happened?
- Which assumption failed?
- Should this strategy be reused in similar contexts?
- What policy or prompt should be adjusted?
```

