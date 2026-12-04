"""Multi-epoch simulation runner, defense A/B comparator, parameter sweeper, and preset scenarios."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import numpy as np
import yaml

from tensorsim.attacks import (
    build_participants,
    compute_validator_weights,
    evolve_miner_qualities,
)
from tensorsim.config import AttackConfig, SimulationConfig, SubnetConfig
from tensorsim.metrics import compute_audit_summary, gini_coefficient, safe_pearson
from tensorsim.yuma import YumaConsensusEngine, YumaEpochResult


PRESET_SCENARIOS: dict[str, SimulationConfig] = {
    "baseline": SimulationConfig(
        epochs=40,
        seed=42,
        subnet=SubnetConfig(
            netuid=1,
            name="Honest-Baseline-SN",
            kappa=0.5,
            alpha=0.1,
            commit_reveal_enabled=False,
            liquid_alpha_enabled=False,
        ),
        attack=AttackConfig(
            scenario_name="baseline",
            description="Healthy Bittensor subnet with honest validators and tiered-quality miners.",
            num_honest_validators=8,
            num_honest_miners=16,
        ),
    ),
    "weight_copying": SimulationConfig(
        epochs=45,
        seed=42,
        subnet=SubnetConfig(
            netuid=18,
            name="WeightCopy-StressTest",
            kappa=0.5,
            alpha=0.1,
            commit_reveal_enabled=False,
            commit_reveal_lag=5,
            liquid_alpha_enabled=False,
            miner_quality_drift=0.10,
        ),
        attack=AttackConfig(
            scenario_name="weight_copying",
            description="Free-riding validators holding 28% stake copy top validator weights every epoch. Toggle Commit-Reveal + Liquid Alpha to measure defense.",
            num_honest_validators=7,
            num_honest_miners=16,
            num_weight_copiers=3,
            weight_copier_stake_share=0.28,
        ),
    ),
    "collusion_cartel": SimulationConfig(
        epochs=40,
        seed=42,
        subnet=SubnetConfig(
            netuid=24,
            name="Collusion-Cartel-Test",
            kappa=0.5,
            alpha=0.12,
            bonds_penalty=1.0,
            commit_reveal_enabled=True,
            liquid_alpha_enabled=True,
        ),
        attack=AttackConfig(
            scenario_name="collusion_cartel",
            description="A validator cartel (35% stake) colludes to inflate 3 low-quality miners (quality=0.12). Tests Yuma kappa-clipping resilience.",
            num_honest_validators=7,
            num_honest_miners=14,
            num_colluding_validators=3,
            colluding_stake_share=0.35,
            num_colluding_miners=3,
            colluding_miner_quality=0.12,
        ),
    ),
    "sybil_flood": SimulationConfig(
        epochs=40,
        seed=42,
        subnet=SubnetConfig(
            netuid=31,
            name="Sybil-Flood-StressTest",
            kappa=0.5,
            alpha=0.1,
            commit_reveal_enabled=True,
            liquid_alpha_enabled=False,
        ),
        attack=AttackConfig(
            scenario_name="sybil_flood",
            description="20 low-effort Sybil miners flood the UID table to farm emissions against 12 honest miners.",
            num_honest_validators=8,
            num_honest_miners=12,
            num_sybil_miners=20,
            sybil_miner_quality=0.14,
        ),
    ),
    "network_stress": SimulationConfig(
        epochs=45,
        seed=42,
        subnet=SubnetConfig(
            netuid=55,
            name="High-Latency-Dropout-Test",
            kappa=0.5,
            alpha=0.15,
            commit_reveal_enabled=True,
            liquid_alpha_enabled=True,
        ),
        attack=AttackConfig(
            scenario_name="network_stress",
            description="Simulated 25% epoch timeout/dropout rate combined with weight copiers to stress-test consensus stability under degraded networking.",
            num_honest_validators=8,
            num_honest_miners=16,
            num_weight_copiers=2,
            weight_copier_stake_share=0.20,
            network_dropout_rate=0.25,
        ),
    ),
}


def list_preset_scenarios() -> list[dict[str, Any]]:
    """Return metadata for all built-in scenarios."""
    items = []
    for key, cfg in PRESET_SCENARIOS.items():
        items.append({
            "id": key,
            "name": cfg.subnet.name,
            "description": cfg.attack.description,
            "epochs": cfg.epochs,
            "config": cfg.model_dump(),
        })
    return items


def load_preset_scenario(name: str) -> SimulationConfig:
    """Load a built-in scenario by name or from a YAML/JSON file path."""
    if name in PRESET_SCENARIOS:
        return PRESET_SCENARIOS[name].model_copy(deep=True)
    path = Path(name)
    if path.exists():
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return SimulationConfig.model_validate(raw)
    raise ValueError(f"Unknown scenario '{name}'. Available: {list(PRESET_SCENARIOS.keys())}")


class SimulationRunner:
    """Runs deterministic multi-epoch Bittensor subnet simulations and produces structured telemetry."""

    def __init__(self, config: SimulationConfig) -> None:
        self.config = config

    def run(self) -> dict[str, Any]:
        """Execute the full simulation and return time-series telemetry, leaderboards, and audit summary."""
        rng = np.random.default_rng(self.config.seed)
        validators, miners = build_participants(self.config, rng)
        v_count = len(validators)
        m_count = len(miners)

        stakes = np.array([v.stake for v in validators], dtype=np.float64)
        qualities = np.array([m.base_quality for m in miners], dtype=np.float64)

        engine = YumaConsensusEngine(self.config.subnet, v_count, m_count)
        weight_history: list[np.ndarray] = []
        quality_history: list[np.ndarray] = []
        epoch_results: list[YumaEpochResult] = []
        timeline: list[dict[str, Any]] = []

        honest_val_idx = [i for i, v in enumerate(validators) if v.strategy == "honest"]
        copier_val_idx = [i for i, v in enumerate(validators) if v.strategy == "weight_copier"]
        collude_val_idx = [i for i, v in enumerate(validators) if v.strategy == "colluding"]
        honest_miner_idx = [j for j, m in enumerate(miners) if m.strategy == "honest"]
        adv_miner_idx = [j for j, m in enumerate(miners) if m.strategy != "honest"]

        cum_miner_em = np.zeros(m_count, dtype=np.float64)
        cum_val_em = np.zeros(v_count, dtype=np.float64)

        for epoch in range(self.config.epochs):
            if epoch > 0:
                qualities = evolve_miner_qualities(
                    qualities, miners, epoch, self.config.subnet.miner_quality_drift, rng
                )
            quality_history.append(qualities.copy())

            # Simulate validator and miner network dropouts
            active_validators = np.array(
                [rng.random() >= v.dropout_prob for v in validators], dtype=bool
            )
            if not active_validators.any():
                active_validators[0] = True

            active_miners = np.array(
                [rng.random() >= m.dropout_prob for m in miners], dtype=bool
            )
            if not active_miners.any():
                active_miners[0] = True

            weights = compute_validator_weights(
                validators=validators,
                miners=miners,
                true_qualities=qualities,
                active_miners=active_miners,
                weight_history=weight_history,
                commit_reveal_enabled=self.config.subnet.commit_reveal_enabled,
                commit_reveal_lag=self.config.subnet.commit_reveal_lag,
                rng=rng,
            )

            res = engine.step(
                epoch=epoch,
                stakes=stakes,
                weights=weights,
                active_validators=active_validators,
            )
            weight_history.append(res.raw_weights.copy())
            epoch_results.append(res)

            cum_miner_em += res.miner_emissions
            cum_val_em += res.validator_emissions

            honest_val_e = float(res.validator_emissions[honest_val_idx].sum()) if honest_val_idx else 0.0
            copier_val_e = float(res.validator_emissions[copier_val_idx].sum()) if copier_val_idx else 0.0
            collude_val_e = float(res.validator_emissions[collude_val_idx].sum()) if collude_val_idx else 0.0
            honest_miner_e = float(res.miner_emissions[honest_miner_idx].sum()) if honest_miner_idx else 0.0
            adv_miner_e = float(res.miner_emissions[adv_miner_idx].sum()) if adv_miner_idx else 0.0

            # Instantaneous copier ROI ratio for plotting
            honest_s = float(stakes[honest_val_idx].sum()) if honest_val_idx else 1.0
            copier_s = float(stakes[copier_val_idx].sum()) if copier_val_idx else 0.0
            copier_roi_ep = (
                (copier_val_e / copier_s) / (honest_val_e / honest_s)
                if copier_s > 0 and honest_val_e > 0
                else 0.0
            )

            timeline.append({
                "epoch": epoch,
                "honest_miner_emission": round(honest_miner_e, 5),
                "adversarial_miner_emission": round(adv_miner_e, 5),
                "honest_validator_emission": round(honest_val_e, 5),
                "copier_validator_emission": round(copier_val_e, 5),
                "colluding_validator_emission": round(collude_val_e, 5),
                "copier_roi_ratio": round(copier_roi_ep, 4),
                "quality_correlation": round(safe_pearson(qualities, res.incentive), 4),
                "miner_gini": round(gini_coefficient(res.miner_emissions), 4),
                "avg_validator_trust": round(float(np.mean(res.validator_trust)), 4),
                "active_validators": int(active_validators.sum()),
                "active_miners": int(active_miners.sum()),
            })

        audit = compute_audit_summary(
            validators=validators,
            miners=miners,
            results=epoch_results,
            quality_history=quality_history,
            commit_reveal_enabled=self.config.subnet.commit_reveal_enabled,
            liquid_alpha_enabled=self.config.subnet.liquid_alpha_enabled,
        )

        last_res = epoch_results[-1]
        last_q = quality_history[-1]

        validator_rows = [
            {
                "uid": v.uid,
                "name": v.name,
                "strategy": v.strategy,
                "stake": round(v.stake, 2),
                "trust": round(float(last_res.validator_trust[i]), 4),
                "dividends": round(float(last_res.dividends[i]), 4),
                "total_tao": round(float(cum_val_em[i]), 4),
                "tao_per_1k_stake": round(float(cum_val_em[i] / (v.stake / 1000.0)), 4),
            }
            for i, v in enumerate(validators)
        ]

        miner_rows = [
            {
                "uid": m.uid,
                "name": m.name,
                "strategy": m.strategy,
                "base_quality": round(m.base_quality, 4),
                "final_quality": round(float(last_q[j]), 4),
                "consensus": round(float(last_res.consensus[j]), 4),
                "trust": round(float(last_res.miner_trust[j]), 4),
                "incentive": round(float(last_res.incentive[j]), 4),
                "total_tao": round(float(cum_miner_em[j]), 4),
            }
            for j, m in enumerate(miners)
        ]

        return {
            "config": self.config.model_dump(),
            "audit": audit,
            "timeline": timeline,
            "validators": sorted(validator_rows, key=lambda r: r["total_tao"], reverse=True),
            "miners": sorted(miner_rows, key=lambda r: r["total_tao"], reverse=True),
        }


def compare_defenses(config: SimulationConfig) -> dict[str, Any]:
    """Run an A/B comparison: Unprotected (Commit-Reveal OFF, Liquid Alpha OFF) vs Protected (ON)."""
    unprotected_cfg = config.model_copy(deep=True)
    unprotected_cfg.subnet.commit_reveal_enabled = False
    unprotected_cfg.subnet.liquid_alpha_enabled = False

    protected_cfg = config.model_copy(deep=True)
    protected_cfg.subnet.commit_reveal_enabled = True
    protected_cfg.subnet.liquid_alpha_enabled = True

    res_off = SimulationRunner(unprotected_cfg).run()
    res_on = SimulationRunner(protected_cfg).run()

    return {
        "scenario": config.attack.scenario_name,
        "unprotected": res_off,
        "protected": res_on,
        "delta": {
            "security_score_gain": round(
                res_on["audit"]["security_score"] - res_off["audit"]["security_score"], 1
            ),
            "copier_roi_reduction": round(
                res_off["audit"]["weight_copier_roi_ratio"]
                - res_on["audit"]["weight_copier_roi_ratio"],
                4,
            ),
            "quality_correlation_gain": round(
                res_on["audit"]["quality_emission_correlation"]
                - res_off["audit"]["quality_emission_correlation"],
                4,
            ),
            "adversarial_val_share_reduction": round(
                res_off["audit"]["adversarial_validator_emission_share"]
                - res_on["audit"]["adversarial_validator_emission_share"],
                4,
            ),
        },
    }


def sweep_parameter(
    config: SimulationConfig,
    param_name: str,
    values: list[float],
) -> list[dict[str, Any]]:
    """Sweep a single SubnetConfig hyperparameter (e.g., kappa, alpha, commit_reveal_lag) across values."""
    results = []
    for val in values:
        cfg = config.model_copy(deep=True)
        if not hasattr(cfg.subnet, param_name):
            raise ValueError(f"Unknown SubnetConfig parameter: {param_name}")
        current = getattr(cfg.subnet, param_name)
        cast_val = int(val) if isinstance(current, int) and not isinstance(current, bool) else float(val)
        setattr(cfg.subnet, param_name, cast_val)
        out = SimulationRunner(cfg).run()
        results.append({
            "param": param_name,
            "value": cast_val,
            "security_score": out["audit"]["security_score"],
            "grade": out["audit"]["grade"],
            "quality_correlation": out["audit"]["quality_emission_correlation"],
            "copier_roi_ratio": out["audit"]["weight_copier_roi_ratio"],
            "collusion_lift_ratio": out["audit"]["collusion_lift_ratio"],
            "adversarial_miner_share": out["audit"]["adversarial_miner_emission_share"],
        })
    return results
