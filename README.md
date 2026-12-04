# TensorSim — Bittensor Subnet Incentive Simulator & Adversarial Stress-Testing Suite

> **Track 2: Developer Tooling & Infrastructure** (Testing Frameworks + Monitoring & Analytics)  
> Local Yuma Consensus simulator, adversarial stress-testing CLI, and real-time analytics dashboard for Bittensor subnet architects.

---

## Why TensorSim?

Designing a Bittensor subnet incentive mechanism is high-stakes: once deployed to Mainnet, subtle flaws in `kappa`, bond EMA (`alpha`), **Commit-Reveal** lag, or **Liquid Alpha** bounds can allow:

- **Weight Copying Validators** to earn `>1.0x` honest validator ROI while paying zero inference/evaluation cost.
- **Collusion Cartels** to breach the consensus clipping threshold and siphon emissions to low-quality miners.
- **Sybil Miner Floods** to dilute honest miner rewards across dozens of low-effort UIDs.
- **Network Dropouts & Latency** to destabilize consensus and validator trust.

**TensorSim** lets subnet owners mathematically simulate, stress-test, and audit their incentive mechanisms locally—in milliseconds, with zero TAO burn—before deploying to Testnet or Mainnet.

---

## Key Features

- **Authentic Yuma Consensus Engine (`tensorsim.yuma`)**: Vectorized NumPy implementation of Bittensor's stake-weighted $\kappa$-median clipping, pre/post-clip ranks, miner & validator trust, `bonds_penalty`, EMA bond accumulation, **Liquid Alpha** dynamic bond adaptation, **Commit-Reveal** weight delay, and 41% / 41% / 18% TAO emission splits.
- **5 Built-in Adversarial & Stress-Test Scenarios (`scenarios/`)**:
  1. `baseline` — Healthy honest subnet benchmark.
  2. `weight_copying` — Free-riding validators copying top honest validator weights (demonstrates Commit-Reveal + Liquid Alpha defense).
  3. `collusion_cartel` — 35% stake cartel inflating low-quality miners (demonstrates $\kappa$-clipping threshold boundary).
  4. `sybil_flood` — 20 low-effort Sybil miners flooding the UID table.
  5. `network_stress` — 25% epoch timeout/dropout rate combined with weight copiers.
- **One-Command A/B Defense Comparison & Hyperparameter Sweeps**: Quantify exact security score improvements and optimal $\kappa$ / $\alpha$ parameters.
- **Interactive Real-Time Web Dashboard (`tensorsim ui`)**: Dark-mode FastAPI + Chart.js interface with live parameter sliders, A/B defense comparison cards, $\kappa$ sensitivity sweep table, diagnostic findings, validator/miner leaderboards, and 1-click Markdown Audit Report export.
- **Automated Security Audit Scoring (0–100, Grade A+ to F)**: Evaluates Quality–Emission correlation, Weight Copier ROI ratio, Collusion Lift, Sybil share, Miner Gini coefficient, and Validator Nakamoto coefficient.

---

## Architecture

```mermaid
flowchart LR
    YAML["Scenario Config (YAML / JSON / UI)"] --> Runner["SimulationRunner"]
    Runner --> Actors["Adversarial Actor Models\n(Honest, WeightCopier, Cartel, Sybil)"]
    Actors --> Yuma["YumaConsensusEngine\n(kappa-clip, Liquid Alpha, Commit-Reveal)"]
    Yuma --> Metrics["Security & Economic Auditor\n(Score 0-100, Gini, Nakamoto, ROI)"]
    Metrics --> CLI["Rich CLI\n(run / compare / sweep)"]
    Metrics --> API["FastAPI Server + REST API"]
    API --> UI["Interactive Web Dashboard\n(Charts, Leaderboards, .md Export)"]
```

For full mathematical equations and adversarial threat models, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Quickstart

### 1. Install

Requires Python 3.10+.

```bash
git clone https://github.com/hsdhdxhhx/tensorsim.git
cd tensorsim
pip install -r requirements.txt
pip install -e . --no-build-isolation --no-deps
```

### 2. Launch the Interactive Dashboard

```bash
tensorsim ui
```

Open **http://127.0.0.1:8000** in your browser (Swagger API docs at **http://127.0.0.1:8000/docs**).

### 3. Run CLI Stress-Tests

```bash
# List all built-in scenarios
tensorsim list-scenarios

# Run a scenario and export a Markdown Security Audit Report
tensorsim run -s weight_copying --output-md audit_report.md

# Run from a custom YAML file
tensorsim run -s scenarios/collusion_cartel.yaml

# A/B compare Unprotected vs Protected (Commit-Reveal + Liquid Alpha)
tensorsim compare -s weight_copying

# Sweep Yuma Consensus kappa to locate the anti-collusion phase transition
tensorsim sweep -s collusion_cartel -p kappa -v 0.25,0.35,0.5,0.65,0.75
```

---

## Verified Benchmark Results

### Weight Copying Defense (`tensorsim compare -s weight_copying`)

| Metric | Unprotected (OFF) | Protected (Commit-Reveal + Liquid Alpha) | Delta |
|---|---:|---:|---:|
| **Security Score** | `72.0 (B)` | **`86.0 (A)`** | **`+14.0`** |
| **Weight Copier ROI Ratio** | `1.039x` | **`0.858x`** | **`-0.182x`** |
| **Adversarial Validator Share** | `28.78%` | **`25.01%`** | **`-3.77%`** |

### Collusion Cartel Threshold (`tensorsim sweep -s collusion_cartel -p kappa`)

| $\kappa$ (Kappa) | Security Score | Grade | Quality–Emission Corr. | Collusion Cartel Lift |
|---:|---:|:---:|---:|---:|
| `0.25` | `40.0` | `D` | `0.1900` | `2.057x` (Breached) |
| `0.35` | `40.0` | `D` | `0.1695` | `2.122x` (Breached) |
| **`0.50`** | **`100.0`** | **`A+`** | **`0.9091`** | **`0.014x` (Neutralized)** |
| **`0.65`** | **`100.0`** | **`A+`** | **`0.9711`** | **`0.035x` (Neutralized)** |

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## Documentation

- [Architecture & Yuma Consensus Math](docs/ARCHITECTURE.md)
- [Business Plan & Go-to-Market Strategy](docs/BUSINESS_PLAN_GTM.md)

---

## License

MIT License — see [LICENSE](LICENSE).
