/* TensorSim Interactive Dashboard Controller */

let scenariosMap = {};
let currentConfig = null;
let emissionsChart = null;
let healthChart = null;

const el = (id) => document.getElementById(id);

async function init() {
  const res = await fetch("/api/scenarios");
  const data = await res.json();
  const select = el("scenario-select");

  data.scenarios.forEach((s) => {
    scenariosMap[s.id] = s;
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = `${s.id} — ${s.name}`;
    select.appendChild(opt);
  });

  // Default to weight_copying so judges immediately see an active adversarial scenario
  select.value = "weight_copying";
  applyScenarioToControls("weight_copying");

  bindEvents();
  await runSimulation();
}

function applyScenarioToControls(scenarioId) {
  const s = scenariosMap[scenarioId];
  if (!s) return;
  currentConfig = structuredClone(s.config);
  el("scenario-desc").textContent = s.description;

  el("input-kappa").value = currentConfig.subnet.kappa;
  el("val-kappa").textContent = Number(currentConfig.subnet.kappa).toFixed(2);

  el("input-alpha").value = currentConfig.subnet.alpha;
  el("val-alpha").textContent = Number(currentConfig.subnet.alpha).toFixed(2);

  el("input-epochs").value = currentConfig.epochs;
  el("val-epochs").textContent = currentConfig.epochs;

  el("input-lag").value = currentConfig.subnet.commit_reveal_lag;
  el("val-lag").textContent = currentConfig.subnet.commit_reveal_lag;

  el("toggle-cr").checked = currentConfig.subnet.commit_reveal_enabled;
  el("toggle-la").checked = currentConfig.subnet.liquid_alpha_enabled;

  const copierPct = currentConfig.attack.num_weight_copiers > 0
    ? Math.round(currentConfig.attack.weight_copier_stake_share * 100)
    : 0;
  el("input-copier-stake").value = copierPct;
  el("val-copier-stake").textContent = `${copierPct}%`;

  const colludePct = currentConfig.attack.num_colluding_validators > 0
    ? Math.round(currentConfig.attack.colluding_stake_share * 100)
    : 0;
  el("input-collude-stake").value = colludePct;
  el("val-collude-stake").textContent = `${colludePct}%`;

  el("input-sybils").value = currentConfig.attack.num_sybil_miners;
  el("val-sybils").textContent = currentConfig.attack.num_sybil_miners;

  const dropoutPct = Math.round(currentConfig.attack.network_dropout_rate * 100);
  el("input-dropout").value = dropoutPct;
  el("val-dropout").textContent = `${dropoutPct}%`;
}

function readConfigFromControls() {
  const cfg = structuredClone(currentConfig);
  cfg.epochs = parseInt(el("input-epochs").value, 10);
  cfg.subnet.kappa = parseFloat(el("input-kappa").value);
  cfg.subnet.alpha = parseFloat(el("input-alpha").value);
  cfg.subnet.commit_reveal_lag = parseInt(el("input-lag").value, 10);
  cfg.subnet.commit_reveal_enabled = el("toggle-cr").checked;
  cfg.subnet.liquid_alpha_enabled = el("toggle-la").checked;

  const copierPct = parseInt(el("input-copier-stake").value, 10);
  cfg.attack.weight_copier_stake_share = copierPct / 100;
  cfg.attack.num_weight_copiers = copierPct > 0 ? Math.max(2, cfg.attack.num_weight_copiers || 3) : 0;

  const colludePct = parseInt(el("input-collude-stake").value, 10);
  cfg.attack.colluding_stake_share = colludePct / 100;
  cfg.attack.num_colluding_validators = colludePct > 0 ? Math.max(2, cfg.attack.num_colluding_validators || 3) : 0;
  cfg.attack.num_colluding_miners = colludePct > 0 ? Math.max(2, cfg.attack.num_colluding_miners || 3) : 0;

  cfg.attack.num_sybil_miners = parseInt(el("input-sybils").value, 10);
  cfg.attack.network_dropout_rate = parseInt(el("input-dropout").value, 10) / 100;

  return cfg;
}

function bindEvents() {
  el("scenario-select").addEventListener("change", async (e) => {
    applyScenarioToControls(e.target.value);
    el("compare-panel").classList.add("hidden");
    el("sweep-panel").classList.add("hidden");
    await runSimulation();
  });

  const bindRange = (id, valId, fmt) => {
    el(id).addEventListener("input", (e) => {
      el(valId).textContent = fmt(e.target.value);
    });
  };
  bindRange("input-kappa", "val-kappa", (v) => Number(v).toFixed(2));
  bindRange("input-alpha", "val-alpha", (v) => Number(v).toFixed(2));
  bindRange("input-epochs", "val-epochs", (v) => v);
  bindRange("input-lag", "val-lag", (v) => v);
  bindRange("input-copier-stake", "val-copier-stake", (v) => `${v}%`);
  bindRange("input-collude-stake", "val-collude-stake", (v) => `${v}%`);
  bindRange("input-sybils", "val-sybils", (v) => v);
  bindRange("input-dropout", "val-dropout", (v) => `${v}%`);

  el("btn-run").addEventListener("click", runSimulation);
  el("btn-compare").addEventListener("click", runCompare);
  el("btn-sweep").addEventListener("click", runSweep);
  el("btn-export").addEventListener("click", exportMarkdown);
  el("close-compare").addEventListener("click", () => el("compare-panel").classList.add("hidden"));
  el("close-sweep").addEventListener("click", () => el("sweep-panel").classList.add("hidden"));

  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const target = btn.dataset.tab;
      el("tab-validators").classList.toggle("hidden", target !== "validators");
      el("tab-miners").classList.toggle("hidden", target !== "miners");
    });
  });
}

async function runSimulation() {
  const cfg = readConfigFromControls();
  const btn = el("btn-run");
  btn.textContent = "⏳ Simulating...";
  btn.disabled = true;

  try {
    const res = await fetch("/api/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cfg),
    });
    const data = await res.json();
    renderResults(data);
  } finally {
    btn.textContent = "▶ Run Simulation";
    btn.disabled = false;
  }
}

function renderResults(data) {
  const a = data.audit;
  el("kpi-score").textContent = `${a.security_score} / 100`;
  const gradeEl = el("kpi-grade");
  gradeEl.textContent = a.grade;
  gradeEl.className = "grade-pill " + (a.security_score >= 80 ? "grade-good" : a.security_score >= 60 ? "grade-warn" : "grade-bad");
  el("kpi-defenses").textContent =
    `Commit-Reveal: ${a.defenses_active.commit_reveal ? "ON" : "OFF"} | Liquid Alpha: ${a.defenses_active.liquid_alpha ? "ON" : "OFF"}`;

  el("kpi-corr").textContent = a.quality_emission_correlation.toFixed(3);
  el("kpi-copier-roi").textContent = a.weight_copier_roi_ratio > 0 ? `${a.weight_copier_roi_ratio.toFixed(2)}x` : "N/A";
  el("kpi-collusion").textContent = a.collusion_lift_ratio > 0 ? `${a.collusion_lift_ratio.toFixed(2)}x` : "N/A";
  el("kpi-decentralization").textContent = `${a.miner_emission_gini.toFixed(2)} / ${a.validator_nakamoto_coefficient}`;
  el("total-tao-badge").textContent = `Total Emitted: ${a.total_tao_emitted.toFixed(2)} τ across ${a.epochs} epochs`;

  renderFindings(a.findings);
  renderCharts(data.timeline);
  renderTables(data.validators, data.miners);
}

function renderFindings(findings) {
  const container = el("findings-list");
  container.innerHTML = "";
  findings.forEach((f) => {
    const div = document.createElement("div");
    div.className = "finding-item";
    div.innerHTML = `
      <span class="sev-pill sev-${f.severity}">${f.severity}</span>
      <div><strong>${f.category}:</strong> ${f.message}</div>
    `;
    container.appendChild(div);
  });
}

function renderCharts(timeline) {
  const labels = timeline.map((t) => `E${t.epoch}`);
  const commonOpts = {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { labels: { color: "#cbd5e1", font: { size: 11 } } },
    },
    scales: {
      x: { ticks: { color: "#8b9bb4", maxTicksLimit: 10 }, grid: { color: "rgba(255,255,255,0.04)" } },
      y: { ticks: { color: "#8b9bb4" }, grid: { color: "rgba(255,255,255,0.06)" } },
    },
  };

  if (emissionsChart) emissionsChart.destroy();
  emissionsChart = new Chart(el("chart-emissions"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Honest Miners (τ)",
          data: timeline.map((t) => t.honest_miner_emission),
          borderColor: "#10b981",
          backgroundColor: "rgba(16, 185, 129, 0.12)",
          fill: true,
          tension: 0.25,
          pointRadius: 0,
        },
        {
          label: "Adversarial Miners (τ)",
          data: timeline.map((t) => t.adversarial_miner_emission),
          borderColor: "#f43f5e",
          backgroundColor: "rgba(244, 63, 94, 0.15)",
          fill: true,
          tension: 0.25,
          pointRadius: 0,
        },
        {
          label: "Honest Validators (τ)",
          data: timeline.map((t) => t.honest_validator_emission),
          borderColor: "#00e5ff",
          borderDash: [4, 3],
          tension: 0.25,
          pointRadius: 0,
        },
        {
          label: "Weight Copiers (τ)",
          data: timeline.map((t) => t.copier_validator_emission),
          borderColor: "#f59e0b",
          tension: 0.25,
          pointRadius: 0,
        },
      ],
    },
    options: commonOpts,
  });

  if (healthChart) healthChart.destroy();
  healthChart = new Chart(el("chart-health"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Quality–Emission Corr.",
          data: timeline.map((t) => t.quality_correlation),
          borderColor: "#00e5ff",
          tension: 0.25,
          pointRadius: 0,
        },
        {
          label: "Weight Copier ROI Ratio",
          data: timeline.map((t) => t.copier_roi_ratio),
          borderColor: "#f59e0b",
          tension: 0.25,
          pointRadius: 0,
        },
        {
          label: "Avg Validator Trust",
          data: timeline.map((t) => t.avg_validator_trust),
          borderColor: "#a855f7",
          borderDash: [4, 4],
          tension: 0.25,
          pointRadius: 0,
        },
      ],
    },
    options: commonOpts,
  });
}

function renderTables(validators, miners) {
  const vBody = el("validators-tbody");
  vBody.innerHTML = validators
    .map(
      (v) => `
      <tr>
        <td>${v.uid}</td>
        <td>${v.name}</td>
        <td><span class="strat-badge strat-${v.strategy}">${v.strategy}</span></td>
        <td>${v.stake.toLocaleString()}</td>
        <td>${v.trust.toFixed(3)}</td>
        <td>${(v.dividends * 100).toFixed(2)}%</td>
        <td>${v.total_tao.toFixed(4)}</td>
        <td>${v.tao_per_1k_stake.toFixed(4)}</td>
      </tr>`
    )
    .join("");

  const mBody = el("miners-tbody");
  mBody.innerHTML = miners
    .map(
      (m) => `
      <tr>
        <td>${m.uid}</td>
        <td>${m.name}</td>
        <td><span class="strat-badge strat-${m.strategy}">${m.strategy}</span></td>
        <td>${m.base_quality.toFixed(3)}</td>
        <td>${m.final_quality.toFixed(3)}</td>
        <td>${m.consensus.toFixed(4)}</td>
        <td>${(m.incentive * 100).toFixed(2)}%</td>
        <td>${m.total_tao.toFixed(4)}</td>
      </tr>`
    )
    .join("");
}

async function runCompare() {
  const cfg = readConfigFromControls();
  const res = await fetch("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cfg),
  });
  const data = await res.json();
  const off = data.unprotected.audit;
  const on = data.protected.audit;
  const d = data.delta;

  el("compare-grid").innerHTML = `
    <div class="compare-card">
      <div class="label">Security Score</div>
      <div class="vals">OFF: ${off.security_score} (${off.grade}) → ON: ${on.security_score} (${on.grade})</div>
      <div class="${d.security_score_gain >= 0 ? "delta-pos" : "delta-neg"}">Delta: ${d.security_score_gain >= 0 ? "+" : ""}${d.security_score_gain}</div>
    </div>
    <div class="compare-card">
      <div class="label">Weight Copier ROI Ratio</div>
      <div class="vals">OFF: ${off.weight_copier_roi_ratio.toFixed(3)}x → ON: ${on.weight_copier_roi_ratio.toFixed(3)}x</div>
      <div class="${d.copier_roi_reduction >= 0 ? "delta-pos" : "delta-neg"}">Suppressed by ${(d.copier_roi_reduction * 100).toFixed(1)}%</div>
    </div>
    <div class="compare-card">
      <div class="label">Quality–Emission Corr.</div>
      <div class="vals">OFF: ${off.quality_emission_correlation.toFixed(3)} → ON: ${on.quality_emission_correlation.toFixed(3)}</div>
      <div class="${d.quality_correlation_gain >= 0 ? "delta-pos" : "delta-neg"}">Delta: ${d.quality_correlation_gain >= 0 ? "+" : ""}${d.quality_correlation_gain.toFixed(3)}</div>
    </div>
    <div class="compare-card">
      <div class="label">Adversarial Val Share</div>
      <div class="vals">OFF: ${(off.adversarial_validator_emission_share * 100).toFixed(2)}% → ON: ${(on.adversarial_validator_emission_share * 100).toFixed(2)}%</div>
      <div class="${d.adversarial_val_share_reduction >= 0 ? "delta-pos" : "delta-neg"}">Reduced by ${(d.adversarial_val_share_reduction * 100).toFixed(2)}%</div>
    </div>
  `;
  el("compare-panel").classList.remove("hidden");
}

async function runSweep() {
  const cfg = readConfigFromControls();
  const res = await fetch("/api/sweep", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ config: cfg, param: "kappa", values: [0.25, 0.35, 0.5, 0.65, 0.75] }),
  });
  const data = await res.json();
  el("sweep-tbody").innerHTML = data.results
    .map(
      (r) => `
      <tr>
        <td>${r.value.toFixed(2)}</td>
        <td>${r.security_score.toFixed(1)}</td>
        <td>${r.grade}</td>
        <td>${r.quality_correlation.toFixed(3)}</td>
        <td>${r.copier_roi_ratio.toFixed(3)}x</td>
        <td>${r.collusion_lift_ratio.toFixed(3)}x</td>
        <td>${(r.adversarial_miner_share * 100).toFixed(2)}%</td>
      </tr>`
    )
    .join("");
  el("sweep-panel").classList.remove("hidden");
}

async function exportMarkdown() {
  const cfg = readConfigFromControls();
  const res = await fetch("/api/report/markdown", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cfg),
  });
  const md = await res.text();
  const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `tensorsim-audit-${cfg.attack.scenario_name}.md`;
  a.click();
  URL.revokeObjectURL(url);
}

init();
