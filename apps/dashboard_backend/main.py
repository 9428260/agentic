from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from packages.common.bootstrap import get_container
from packages.common.workflow import (
    dashboard_payload,
    latest_timeline_payload,
    list_scenarios,
    run_demo_flow,
    start_demo_run_async,
    timeline_by_run_id,
)
from packages.domain.models import (
    AgentProtocolMessage,
    DashboardSummary,
    DemoRunRequest,
    DemoRunResponse,
    IncidentRecord,
    ScenarioDefinition,
    TimelineRun,
)


def create_app() -> FastAPI:
    app = FastAPI(title="Agentic Energy Dashboard Backend", version="0.1.0")
    get_container()

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return """
<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Agentic Energy Control Console</title>
  <style>
    :root {
      --bg: #efe5d6;
      --ink: #1d2626;
      --muted: #66706a;
      --panel: rgba(255,255,255,0.76);
      --line: rgba(29,38,38,0.1);
      --accent: #155e63;
      --accent-soft: rgba(21,94,99,0.08);
      --nav: #183836;
      --nav-soft: #224744;
      --warn: #b46a21;
      --danger: #9c2c2d;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Pretendard", "Noto Sans KR", sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at top right, rgba(21,94,99,0.12), transparent 24%),
        linear-gradient(180deg, #f4ecdf 0%, #ebdfcd 100%);
    }
    .shell {
      display: grid;
      grid-template-columns: 300px 1fr;
      min-height: 100vh;
    }
    .lnb {
      padding: 24px 18px;
      background:
        linear-gradient(180deg, rgba(24,56,54,0.98), rgba(34,71,68,0.98)),
        radial-gradient(circle at top left, rgba(255,255,255,0.08), transparent 35%);
      color: #f5efe6;
      border-right: 1px solid rgba(255,255,255,0.08);
      display: grid;
      align-content: start;
      gap: 18px;
    }
    .brand {
      border-bottom: 1px solid rgba(255,255,255,0.09);
      padding-bottom: 14px;
    }
    .brand .eyebrow {
      font-size: 12px;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      color: rgba(245,239,230,0.64);
    }
    .brand h1 {
      margin: 10px 0 8px;
      font-size: 25px;
      letter-spacing: -0.04em;
    }
    .brand p {
      margin: 0;
      font-size: 13px;
      color: rgba(245,239,230,0.72);
      line-height: 1.6;
    }
    .lnb-section {
      display: grid;
      gap: 10px;
    }
    .lnb-label {
      font-size: 12px;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: rgba(245,239,230,0.56);
    }
    .scenario-list {
      display: grid;
      gap: 10px;
    }
    .scenario-item {
      padding: 14px;
      border-radius: 18px;
      border: 1px solid rgba(255,255,255,0.08);
      background: rgba(255,255,255,0.04);
      cursor: pointer;
      transition: transform .16s ease, border-color .16s ease;
    }
    .scenario-item:hover { transform: translateY(-1px); }
    .scenario-item.active {
      border-color: rgba(210,231,220,0.34);
      background: linear-gradient(135deg, rgba(210,231,220,0.18), rgba(255,255,255,0.05));
    }
    .scenario-name {
      font-size: 15px;
      font-weight: 700;
      margin-bottom: 6px;
    }
    .scenario-desc {
      font-size: 13px;
      color: rgba(245,239,230,0.74);
      line-height: 1.5;
    }
    .scenario-agents {
      margin-top: 8px;
      font-size: 12px;
      color: rgba(245,239,230,0.54);
    }
    .run-button {
      border: 0;
      border-radius: 16px;
      background: linear-gradient(135deg, #cb7440, #af4d24);
      color: white;
      padding: 14px 16px;
      font-weight: 800;
      cursor: pointer;
      box-shadow: 0 14px 30px rgba(175,77,36,0.25);
      text-align: left;
    }
    .run-button:disabled { opacity: 0.65; cursor: progress; }
    .run-status {
      font-size: 13px;
      color: rgba(245,239,230,0.72);
      line-height: 1.5;
    }
    .workspace {
      padding: 28px;
      display: grid;
      gap: 20px;
    }
    .hero {
      padding: 26px;
      border: 1px solid var(--line);
      border-radius: 24px;
      background: linear-gradient(135deg, rgba(255,255,255,0.82), rgba(215,236,225,0.7));
      box-shadow: 0 18px 44px rgba(54,60,54,0.08);
      display: grid;
      gap: 14px;
    }
    .hero h2 {
      margin: 0;
      font-size: 32px;
      letter-spacing: -0.04em;
    }
    .hero p {
      margin: 0;
      color: var(--muted);
      line-height: 1.6;
    }
    .hero-meta {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      border-radius: 999px;
      padding: 6px 11px;
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 12px;
      font-weight: 700;
    }
    .agent-strip {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }
    .agent-pill {
      padding: 8px 11px;
      border-radius: 999px;
      border: 1px solid rgba(21,94,99,0.14);
      background: rgba(255,255,255,0.72);
      color: var(--accent);
      font-size: 12px;
      font-weight: 700;
    }
    .content {
      display: grid;
      grid-template-columns: 1.18fr 0.82fr;
      gap: 20px;
    }
    .panel {
      padding: 22px;
      border: 1px solid var(--line);
      border-radius: 24px;
      background: var(--panel);
      backdrop-filter: blur(14px);
      box-shadow: 0 18px 44px rgba(54,60,54,0.08);
    }
    .panel h3 {
      margin: 0 0 14px;
      font-size: 20px;
      letter-spacing: -0.03em;
    }
    .timeline {
      display: grid;
      gap: 14px;
    }
    .timeline-item {
      position: relative;
      padding: 0 0 0 26px;
      margin-left: 8px;
      border-left: 2px solid rgba(21,94,99,0.14);
    }
    .timeline-item::before {
      content: "";
      position: absolute;
      left: -8px;
      top: 4px;
      width: 14px;
      height: 14px;
      border-radius: 999px;
      background: var(--accent);
      box-shadow: 0 0 0 5px rgba(21,94,99,0.1);
    }
    .timeline-item.warning::before { background: var(--warn); box-shadow: 0 0 0 5px rgba(180,106,33,0.12); }
    .timeline-item.rejected::before { background: var(--danger); box-shadow: 0 0 0 5px rgba(156,44,45,0.12); }
    .timeline-meta {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin-bottom: 6px;
      font-size: 12px;
      color: var(--muted);
    }
    .timeline-title {
      font-weight: 800;
      margin-bottom: 6px;
    }
    .timeline-detail {
      line-height: 1.5;
    }
    .timeline-agent {
      margin-top: 6px;
      font-size: 12px;
      color: var(--accent);
      font-weight: 700;
    }
    .kpis {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    .kpi-card {
      padding: 16px;
      border-radius: 18px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.76);
    }
    .kpi-label {
      font-size: 13px;
      color: var(--muted);
      margin-bottom: 8px;
    }
    .kpi-value {
      font-size: 24px;
      font-weight: 800;
      letter-spacing: -0.04em;
    }
    .json {
      margin-top: 14px;
      padding: 14px;
      border-radius: 16px;
      border: 1px solid var(--line);
      background: rgba(29,38,38,0.04);
      font-size: 12px;
      color: var(--muted);
      white-space: pre-wrap;
      overflow: auto;
      max-height: 280px;
    }
    .recall-list {
      display: grid;
      gap: 12px;
      margin-top: 16px;
    }
    .recall-card {
      padding: 14px;
      border-radius: 18px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.72);
    }
    .recall-head {
      display: flex;
      justify-content: space-between;
      gap: 8px;
      align-items: center;
      margin-bottom: 8px;
    }
    .recall-title {
      font-size: 14px;
      font-weight: 800;
    }
    .recall-score {
      font-size: 12px;
      color: var(--accent);
      font-weight: 700;
    }
    .recall-type {
      display: inline-flex;
      margin-bottom: 8px;
      padding: 4px 8px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 11px;
      font-weight: 700;
    }
    .recall-summary {
      font-size: 13px;
      line-height: 1.5;
      color: var(--ink);
    }
    .recall-meta {
      margin-top: 8px;
      font-size: 12px;
      color: var(--muted);
      line-height: 1.5;
    }
    @media (max-width: 980px) {
      .shell { grid-template-columns: 1fr; }
      .content { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <aside class="lnb">
      <section class="brand">
        <div class="eyebrow">Agentic AI Product</div>
        <h1>Energy Control Console</h1>
        <p>시나리오마다 활성 agent 구성이 달라지는 자율 운영 제품 화면</p>
      </section>
      <section class="lnb-section">
        <div class="lnb-label">Scenarios</div>
        <div id="scenarioList" class="scenario-list"></div>
      </section>
      <section class="lnb-section">
        <div class="lnb-label">Run Control</div>
        <button id="runBtn" class="run-button">데모 실행</button>
        <div id="statusText" class="run-status">대기 중</div>
      </section>
    </aside>
    <main class="workspace">
      <section class="hero">
        <div class="hero-meta">
          <span id="scenarioBadge" class="badge">TOU Optimization</span>
          <span id="runBadge" class="badge">대기</span>
        </div>
        <h2 id="heroTitle">TOU Optimization</h2>
        <p id="heroDescription">선택한 시나리오에 따라 agent 조합이 바뀌고 timeline 단계도 함께 달라집니다.</p>
        <div id="agentStrip" class="agent-strip"></div>
      </section>
      <section class="content">
        <section class="panel">
          <h3>실행 타임라인</h3>
          <div id="timeline" class="timeline"></div>
        </section>
        <section class="panel">
          <h3>KPI 요약</h3>
          <div id="kpis" class="kpis"></div>
          <h3 style="margin-top:18px;">참고한 유사 사례</h3>
          <div id="recallList" class="recall-list"></div>
          <div id="rawSummary" class="json"></div>
        </section>
      </section>
    </main>
  </div>
  <script>
    const runBtn = document.getElementById("runBtn");
    const statusText = document.getElementById("statusText");
    const scenarioListEl = document.getElementById("scenarioList");
    const scenarioBadgeEl = document.getElementById("scenarioBadge");
    const runBadgeEl = document.getElementById("runBadge");
    const heroTitleEl = document.getElementById("heroTitle");
    const heroDescriptionEl = document.getElementById("heroDescription");
    const agentStripEl = document.getElementById("agentStrip");
    const timelineEl = document.getElementById("timeline");
    const kpisEl = document.getElementById("kpis");
    const recallListEl = document.getElementById("recallList");
    const rawSummaryEl = document.getElementById("rawSummary");
    let scenarios = [];
    let selectedScenarioId = "tou_optimization";
    let activeRunId = null;
    let pollHandle = null;

    const stageMap = {
      scenario: "시나리오",
      ingest: "적재",
      translate: "해석",
      planner_graph: "그래프 생성",
      goal_interpreter: "목표 해석",
      forecast_auditor: "예측 점검",
      market_agent: "시장 분석",
      plan: "계획",
      optimizer: "최적화",
      critic: "비판 검토",
      policy: "정책 검증",
      human_interface: "운영자 인터페이스",
      execute: "실행",
      evaluate: "평가",
      memory: "메모리",
      deepagents_dispatch: "실행 wave 선택",
      error: "오류"
    };

    const statusMap = {
      ready: "대기",
      running: "실행 중",
      completed: "완료",
      failed: "실패",
      warning: "주의",
      rejected: "거부"
    };

    const artifactTypeMap = {
      protocol_message: "프로토콜 메시지",
      evaluation: "평가 기록",
      incident: "사고 기록",
      memory: "전략 메모리"
    };

    function translateStage(stage) {
      return stageMap[stage] || stage;
    }

    function translateStatus(status) {
      return statusMap[String(status || "").toLowerCase()] || status;
    }

    function translateArtifactType(type) {
      return artifactTypeMap[type] || type;
    }

    function kpiCard(label, value) {
      return `<article class="kpi-card"><div class="kpi-label">${label}</div><div class="kpi-value">${value}</div></article>`;
    }

    function renderScenarioHeader(run = null) {
      const scenario = scenarios.find((item) => item.scenario_id === (run ? run.scenario_id : selectedScenarioId));
      if (!scenario) return;
      scenarioBadgeEl.textContent = scenario.name;
      heroTitleEl.textContent = scenario.name;
      heroDescriptionEl.textContent = scenario.description;
      runBadgeEl.textContent = run ? translateStatus(run.status) : "대기";
      const activeAgents = run && run.active_agents && run.active_agents.length ? run.active_agents : scenario.preferred_agents;
      agentStripEl.innerHTML = activeAgents.map((agent) => `<span class="agent-pill">${agent}</span>`).join("");
    }

    function renderScenarios() {
      scenarioListEl.innerHTML = scenarios.map((scenario) => `
        <article class="scenario-item ${scenario.scenario_id === selectedScenarioId ? "active" : ""}" data-scenario-id="${scenario.scenario_id}">
          <div class="scenario-name">${scenario.name}</div>
          <div class="scenario-desc">${scenario.description}</div>
          <div class="scenario-agents">${scenario.preferred_agents.join(" / ")}</div>
        </article>
      `).join("");
      [...scenarioListEl.querySelectorAll(".scenario-item")].forEach((item) => {
        item.addEventListener("click", () => {
          selectedScenarioId = item.dataset.scenarioId;
          renderScenarios();
          renderScenarioHeader();
        });
      });
    }

    function renderTimeline(run) {
      if (!run || !run.events || run.events.length === 0) {
        timelineEl.innerHTML = '<div class="run-status">아직 실행 이력이 없습니다.</div>';
        return;
      }
      const orderedEvents = [...run.events].sort((left, right) => new Date(right.event_time) - new Date(left.event_time));
      timelineEl.innerHTML = orderedEvents.map((event) => `
        <article class="timeline-item ${event.status}">
          <div class="timeline-meta">
            <span>${new Date(event.event_time).toLocaleString()}</span>
            <span>${translateStage(event.stage)}</span>
            <span>${translateStatus(event.status)}</span>
          </div>
          <div class="timeline-title">${event.title}</div>
          <div class="timeline-detail">${event.detail}</div>
          ${event.metadata && event.metadata.agent ? `<div class="timeline-agent">${event.metadata.agent}</div>` : ""}
        </article>
      `).join("");
    }

    function renderSummary(summary, kpi) {
      if (!summary || !kpi) {
        kpisEl.innerHTML = "";
        rawSummaryEl.textContent = "요약 정보가 없습니다.";
        return;
      }
      kpisEl.innerHTML = [
        kpiCard("평가 횟수", String(kpi.evaluation_count)),
        kpiCard("총 절감액", `${Math.round(kpi.total_cost_saving_krw).toLocaleString()} KRW`),
        kpiCard("평균 Gap Ratio", String(kpi.average_gap_ratio)),
        kpiCard("승인 대기", String(summary.pending_approvals)),
      ].join("");
      rawSummaryEl.textContent = JSON.stringify({ summary, kpi }, null, 2);
    }

    function renderRecall(run) {
      const recalls = run && run.semantic_recall ? run.semantic_recall : [];
      if (!recalls.length) {
        recallListEl.innerHTML = '<div class="run-status">참고한 유사 사례가 아직 없습니다.</div>';
        return;
      }
      recallListEl.innerHTML = recalls.map((item) => {
        const meta = item.metadata ? Object.entries(item.metadata).map(([key, value]) => `${key}: ${value}`).join(" / ") : "";
        return `
          <article class="recall-card">
            <div class="recall-head">
              <div class="recall-title">${item.title}</div>
              <div class="recall-score">유사도 ${Number(item.score).toFixed(3)}</div>
            </div>
            <div class="recall-type">${translateArtifactType(item.artifact_type)}</div>
            <div class="recall-summary">${item.summary}</div>
            ${meta ? `<div class="recall-meta">${meta}</div>` : ""}
          </article>
        `;
      }).join("");
    }

    async function loadInitial() {
      const [scenarioResp, timelineResp, summaryResp, kpiResp] = await Promise.all([
        fetch("/scenarios"),
        fetch("/timeline/latest"),
        fetch("/summary"),
        fetch("/kpi"),
      ]);
      scenarios = await scenarioResp.json();
      const timeline = timelineResp.status === 200 ? await timelineResp.json() : null;
      const summary = await summaryResp.json();
      const kpi = await kpiResp.json();
      renderScenarios();
      renderScenarioHeader(timeline);
      renderTimeline(timeline);
      renderRecall(timeline);
      renderSummary(summary, kpi);
    }

    async function pollRun(runId) {
      const [timelineResp, summaryResp, kpiResp] = await Promise.all([
        fetch(`/timeline/${runId}`),
        fetch("/summary"),
        fetch("/kpi"),
      ]);
      if (timelineResp.status !== 200) {
        statusText.textContent = "타임라인 조회 실패";
        clearInterval(pollHandle);
        pollHandle = null;
        runBtn.disabled = false;
        return;
      }
      const run = await timelineResp.json();
      const summary = await summaryResp.json();
      const kpi = await kpiResp.json();
      renderScenarioHeader(run);
      renderTimeline(run);
      renderRecall(run);
      renderSummary(summary, kpi);
      statusText.textContent = `실행 상태: ${translateStatus(run.status)}`;
      if (run.status === "completed" || run.status === "failed") {
        statusText.textContent = `실행 상태: ${translateStatus(run.status)}`;
        runBadgeEl.textContent = translateStatus(run.status);
        clearInterval(pollHandle);
        pollHandle = null;
        runBtn.disabled = false;
      }
    }

    runBtn.addEventListener("click", async () => {
      runBtn.disabled = true;
      statusText.textContent = "데모 실행 중";
      try {
        const response = await fetch("/demo/run/start", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            site_id: "site_001",
            sample_path: "data/samples/site_001_ingest.json",
            force_execute: true,
            scenario_id: selectedScenarioId
          })
        });
        const result = await response.json();
        activeRunId = result.run_id;
        runBadgeEl.textContent = translateStatus(result.status);
        if (pollHandle) clearInterval(pollHandle);
        await pollRun(activeRunId);
        pollHandle = setInterval(() => pollRun(activeRunId), 1000);
      } catch (error) {
        statusText.textContent = "실행 실패";
        runBtn.disabled = false;
      }
    });

    loadInitial();
  </script>
</body>
</html>
        """

    @app.get("/summary", response_model=DashboardSummary)
    def summary() -> DashboardSummary:
        return DashboardSummary.model_validate(dashboard_payload())

    @app.get("/kpi")
    def kpi() -> dict:
        container = get_container()
        return container.evaluator.summary(container.repository.list_evaluations()).model_dump()

    @app.get("/incidents", response_model=list[IncidentRecord])
    def incidents() -> list[IncidentRecord]:
        return get_container().repository.list_incidents()

    @app.get("/timeline/latest", response_model=TimelineRun | None)
    def latest_timeline() -> TimelineRun | None:
        return latest_timeline_payload()

    @app.get("/timeline/{run_id}", response_model=TimelineRun)
    def timeline(run_id: str) -> TimelineRun:
        run = timeline_by_run_id(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="timeline run not found")
        return run

    @app.get("/protocol/{run_id}", response_model=list[AgentProtocolMessage])
    def protocol_messages(run_id: str) -> list[AgentProtocolMessage]:
        run = timeline_by_run_id(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="timeline run not found")
        return get_container().repository.list_protocol_messages(run_id)

    @app.get("/scenarios", response_model=list[ScenarioDefinition])
    def scenarios() -> list[ScenarioDefinition]:
        return list_scenarios()

    @app.post("/demo/run", response_model=DemoRunResponse)
    def demo_run(payload: DemoRunRequest) -> DemoRunResponse:
        return run_demo_flow(payload)

    @app.post("/demo/run/start")
    def demo_run_start(payload: DemoRunRequest) -> dict[str, str]:
        run = start_demo_run_async(payload)
        return {"run_id": run.run_id, "status": run.status}

    return app


app = create_app()
