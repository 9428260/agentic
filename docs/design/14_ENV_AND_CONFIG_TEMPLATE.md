# Environment and Config Template

## .env 예시

```dotenv
APP_ENV=local
LOG_LEVEL=INFO
API_PORT=8080
POSTGRES_DSN=postgresql://user:pass@localhost:5432/energy_ai
REDIS_URL=redis://localhost:6379/0
TIMESERIES_DSN=postgresql://user:pass@localhost:5432/energy_ts
OPENAI_MODEL=gpt-5
PLANNER_MAX_TOKENS=4000
CRITIC_MAX_TOKENS=2500
DEFAULT_TIMEZONE=Asia/Seoul
```

## policy.yaml 예시

```yaml
ess:
  soc_min: 0.10
  soc_max: 0.90
  max_charge_kw: 50
  max_discharge_kw: 50

grid:
  contract_power_kw: 300
  reverse_power_limit_kw: 30

economics:
  min_expected_value_krw: 0
  uncertainty_haircut_ratio: 0.2

approval:
  require_human_if_expected_delta_krw_gt: 100000
  require_human_if_data_quality_below: 0.6
```

## prompts/planner.yaml 예시

```yaml
name: planner
version: v1
response_format: json
strict_schema: true
```

