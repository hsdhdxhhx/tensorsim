# TensorSim Technical Architecture

## 1. Yuma Consensus Mathematical Specification

TensorSim implements the core epoch calculation of Bittensor Subtensor's Yuma Consensus in `src/tensorsim/yuma.py`.

Given $V$ validators with stake vector $S \in \mathbb{R}_{\ge 0}^V$ and row-normalized weight matrix $W \in [0, 1]^{V \times M}$ over $M$ miners:

1. **Stake Normalization** (enforcing `active_validators` and `min_stake_threshold`):
   $$\hat{S}_i = \frac{S_i \cdot \mathbb{I}[\text{active}_i \land S_i \ge S_{\min}]}{\sum_k S_k \cdot \mathbb{I}[\text{active}_k \land S_k \ge S_{\min}]}$$

2. **Stake-Weighted $\kappa$-Median Consensus ($C_j$)**:
   For each miner $j$, validators are sorted in descending order of $W_{ij}$. The consensus weight $C_j$ is the largest weight $w$ such that:
   $$\sum_{i : W_{ij} \ge w} \hat{S}_i \ge \kappa$$

3. **Weight Clipping & Miner Incentive ($I_j$)**:
   $$\bar{W}_{ij} = \min(W_{ij}, C_j), \qquad R_j = \sum_i \hat{S}_i \bar{W}_{ij}, \qquad I_j = \frac{R_j}{\sum_k R_k}$$

4. **Trust Scores**:
   - **Miner Trust**: $T_j = R_j / R_j^{\text{pre}}$, where $R_j^{\text{pre}} = \sum_i \hat{S}_i W_{ij}$.
   - **Validator Trust**: $T_i^v = \sum_j \bar{W}_{ij}$.

5. **Bonds with Penalty & Liquid Alpha EMA**:
   $$\tilde{W}_{ij} = (1 - p) W_{ij} + p \bar{W}_{ij}, \qquad \Delta B_{ij} = \frac{\hat{S}_i \tilde{W}_{ij}}{\sum_k \hat{S}_k \tilde{W}_{kj}}$$
   $$B_{ij}^{(t)} = \alpha_{ij} \Delta B_{ij} + (1 - \alpha_{ij}) B_{ij}^{(t-1)}$$
   When **Liquid Alpha** is enabled, $\alpha_{ij} \in [\alpha_{\text{low}}, \alpha_{\text{high}}]$ is modulated by a sigmoid of distance $|W_{ij} - C_j|$ so consensus-aligned validators rapidly accumulate bonds while stale weight copiers lag behind.

6. **Validator Dividends & TAO Emissions**:
   $$D_i = \frac{\sum_j B_{ij}^{(t)} I_j}{\sum_k \sum_j B_{kj}^{(t)} I_j}$$
   Emissions per tempo $E$ are split by `owner_cut` (18%), `miner_share` (41%), and `validator_share` (41%).

---

## 2. Adversarial Threat Models (`src/tensorsim/attacks.py`)

| Threat Actor | Mechanism | Defense Tested |
|---|---|---|
| **Weight Copier** | Copies top honest validator's weights with zero evaluation cost. | **Commit-Reveal** forces $\Delta$-epoch lag; under miner quality drift, stale weights diverge from consensus and lose bonds under **Liquid Alpha**. |
| **Collusion Cartel** | Validators allocate 85% weight to low-quality cartel miners + 15% camouflage. | **Yuma $\kappa$-Clipping** clips cartel weights to $0$ as long as cartel stake $< \kappa$. |
| **Sybil Miner Flood** | Registers many low-quality UIDs to farm baseline emissions. | **Power-sharpened scoring** + consensus weighting compresses low-quality Sybil share. |
| **Network Dropout** | Random per-epoch validator/miner timeouts (`dropout_prob`). | Tests consensus stability, trust degradation, and bond resilience under packet loss. |

---

## 3. Security Audit Scoring (`src/tensorsim/metrics.py`)

Each simulation run yields an automated **0–100 Security Score** and letter grade (`A+` through `F`) combining:
- Quality–Emission Pearson correlation (target $\ge 0.75$)
- Weight Copier ROI Ratio relative to honest validators (critical if $\ge 0.90\text{x}$)
- Collusion Cartel Lift Ratio (critical if $\ge 0.80\text{x}$)
- Sybil Miner Emission Share (high risk if $\ge 15\%$)
- Validator Nakamoto Coefficient & Miner Emission Gini Coefficient
