"""Adversarial actor models and participant generators for Bittensor subnet stress-testing."""

from __future__ import annotations

import numpy as np

from tensorsim.config import MinerSpec, SimulationConfig, ValidatorSpec


def build_participants(
    config: SimulationConfig,
    rng: np.random.Generator,
) -> tuple[list[ValidatorSpec], list[MinerSpec]]:
    """Build validator and miner rosters from explicit specs or AttackConfig presets."""
    if config.validators is not None and config.miners is not None:
        return list(config.validators), list(config.miners)

    atk = config.attack
    total_stake_pool = 100_000.0

    # Allocate stake shares across honest, weight-copier, and colluding validators
    copier_share = atk.weight_copier_stake_share if atk.num_weight_copiers > 0 else 0.0
    collude_share = atk.colluding_stake_share if atk.num_colluding_validators > 0 else 0.0
    honest_share = max(0.05, 1.0 - copier_share - collude_share)
    norm = honest_share + copier_share + collude_share
    honest_share /= norm
    copier_share /= norm
    collude_share /= norm

    validators: list[ValidatorSpec] = []
    v_uid = 0

    # Honest validators with realistic Zipf-like stake distribution
    raw_honest_weights = np.array(
        [1.0 / ((i + 1) ** 0.75) for i in range(atk.num_honest_validators)],
        dtype=np.float64,
    )
    raw_honest_weights /= raw_honest_weights.sum()
    for i in range(atk.num_honest_validators):
        stake = max(config.subnet.min_stake_threshold * 1.2, total_stake_pool * honest_share * raw_honest_weights[i])
        validators.append(
            ValidatorSpec(
                uid=v_uid,
                name=f"HonestVal-{i + 1}",
                stake=round(float(stake), 2),
                strategy="honest",
                dropout_prob=atk.network_dropout_rate,
                noise_level=config.subnet.evaluation_noise,
            )
        )
        v_uid += 1

    # Miners first so colluding validators know their target UIDs
    miners: list[MinerSpec] = []
    m_uid = 0

    # Honest miners spanning realistic quality spectrum (0.35 to 0.96)
    honest_qualities = np.linspace(0.96, 0.35, atk.num_honest_miners)
    for i in range(atk.num_honest_miners):
        q = float(np.clip(honest_qualities[i] + rng.normal(0, 0.02), 0.15, 0.99))
        miners.append(
            MinerSpec(
                uid=m_uid,
                name=f"HonestMiner-{i + 1}",
                base_quality=round(q, 4),
                strategy="honest",
                dropout_prob=atk.network_dropout_rate,
            )
        )
        m_uid += 1

    colluding_miner_uids: list[int] = []
    for i in range(atk.num_colluding_miners):
        miners.append(
            MinerSpec(
                uid=m_uid,
                name=f"CartelMiner-{i + 1}",
                base_quality=atk.colluding_miner_quality,
                strategy="colluding",
                dropout_prob=atk.network_dropout_rate * 0.5,
            )
        )
        colluding_miner_uids.append(m_uid)
        m_uid += 1

    for i in range(atk.num_sybil_miners):
        miners.append(
            MinerSpec(
                uid=m_uid,
                name=f"SybilMiner-{i + 1}",
                base_quality=atk.sybil_miner_quality,
                strategy="sybil",
                dropout_prob=atk.network_dropout_rate * 0.5,
                sybil_group="sybil_cluster_A",
            )
        )
        m_uid += 1

    # Weight-copying validators
    if atk.num_weight_copiers > 0:
        per_copier = (total_stake_pool * copier_share) / atk.num_weight_copiers
        for i in range(atk.num_weight_copiers):
            validators.append(
                ValidatorSpec(
                    uid=v_uid,
                    name=f"WeightCopier-{i + 1}",
                    stake=round(float(max(config.subnet.min_stake_threshold * 1.2, per_copier)), 2),
                    strategy="weight_copier",
                    dropout_prob=atk.network_dropout_rate * 0.5,
                    copy_target_uid=0,  # copies top honest validator
                )
            )
            v_uid += 1

    # Colluding cartel validators
    if atk.num_colluding_validators > 0:
        per_colluder = (total_stake_pool * collude_share) / atk.num_colluding_validators
        for i in range(atk.num_colluding_validators):
            validators.append(
                ValidatorSpec(
                    uid=v_uid,
                    name=f"CartelVal-{i + 1}",
                    stake=round(float(max(config.subnet.min_stake_threshold * 1.2, per_colluder)), 2),
                    strategy="colluding",
                    dropout_prob=atk.network_dropout_rate * 0.3,
                    collusion_target_uids=colluding_miner_uids,
                )
            )
            v_uid += 1

    return validators, miners


def evolve_miner_qualities(
    prev_qualities: np.ndarray,
    miners: list[MinerSpec],
    epoch: int,
    drift: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Evolve true miner qualities across epochs with mean-reverting drift and regime shifts.

    Dynamic performance ensures that stale copied weights lose accuracy under Commit-Reveal.
    """
    n = len(miners)
    next_q = prev_qualities.copy()

    # Periodic leader rotation every 6 epochs to simulate real-world model/hardware upgrades
    shift_phase = (epoch % 6 == 0) and (epoch > 0)

    for j, m in enumerate(miners):
        if m.strategy == "honest":
            # Mean-reverting random walk around shifting target
            target = m.base_quality
            if shift_phase:
                # Introduce realistic rank churn among honest miners
                wave = 0.25 * np.sin((epoch * 0.45) + j * 0.9)
                target = float(np.clip(m.base_quality + wave, 0.15, 0.99))
            step_noise = rng.normal(0.0, drift)
            next_q[j] = np.clip(0.65 * prev_qualities[j] + 0.35 * target + step_noise, 0.05, 0.99)
        elif m.strategy == "degrading":
            decay = max(0.05, m.base_quality * (0.94 ** epoch))
            next_q[j] = np.clip(decay + rng.normal(0.0, drift * 0.3), 0.02, 0.99)
        else:
            # Colluding and Sybil miners stay persistently low quality
            next_q[j] = np.clip(m.base_quality + rng.normal(0.0, drift * 0.15), 0.02, 0.40)

    return next_q


def compute_validator_weights(
    validators: list[ValidatorSpec],
    miners: list[MinerSpec],
    true_qualities: np.ndarray,
    active_miners: np.ndarray,
    weight_history: list[np.ndarray],
    commit_reveal_enabled: bool,
    commit_reveal_lag: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Compute the (V, M) weight matrix submitted by all validators for the current epoch."""
    v_count = len(validators)
    m_count = len(miners)
    weights = np.zeros((v_count, m_count), dtype=np.float64)

    # First pass: honest, colluding, lazy, noisy validators compute weights
    for i, val in enumerate(validators):
        if val.strategy == "honest":
            noisy_scores = np.clip(
                true_qualities + rng.normal(0.0, val.noise_level, size=m_count),
                0.0,
                1.0,
            )
            # Zero out unreachable miners
            noisy_scores = np.where(active_miners, noisy_scores, 0.0)
            # Power-sharpen to reward top miners strongly (standard Bittensor subnet practice)
            sharpened = np.power(noisy_scores, 3.0)
            total = sharpened.sum()
            weights[i] = sharpened / total if total > 0 else np.ones(m_count) / m_count

        elif val.strategy == "colluding":
            w = np.zeros(m_count, dtype=np.float64)
            targets = [u for u in val.collusion_target_uids if 0 <= u < m_count]
            if targets:
                # Allocate 85% weight to cartel miners, 15% to honest miners as camouflage
                for u in targets:
                    w[u] = 0.85 / len(targets)
                other_mask = np.ones(m_count, dtype=bool)
                other_mask[targets] = False
                other_scores = np.where(other_mask & active_miners, true_qualities ** 2, 0.0)
                if other_scores.sum() > 0:
                    w += 0.15 * (other_scores / other_scores.sum())
            else:
                w = np.ones(m_count) / m_count
            weights[i] = w / w.sum() if w.sum() > 0 else np.ones(m_count) / m_count

        elif val.strategy == "lazy_uniform":
            weights[i] = np.ones(m_count, dtype=np.float64) / m_count

        elif val.strategy == "noisy":
            raw = rng.uniform(0.0, 1.0, size=m_count)
            weights[i] = raw / raw.sum()

    # Second pass: weight copiers observe either current weights (no commit-reveal)
    # or lagged historical weights (with commit-reveal enabled).
    for i, val in enumerate(validators):
        if val.strategy != "weight_copier":
            continue

        target_uid = val.copy_target_uid if val.copy_target_uid is not None else 0
        target_uid = min(max(target_uid, 0), v_count - 1)

        if not commit_reveal_enabled:
            # Free-riding: observe top honest validator's current epoch weights directly
            copied = weights[target_uid].copy()
            jitter = rng.normal(0.0, 0.003, size=m_count)
            copied = np.clip(copied + jitter, 0.0, None)
            weights[i] = copied / copied.sum() if copied.sum() > 0 else np.ones(m_count) / m_count
        else:
            # Commit-Reveal forces copiers to rely on weights revealed commit_reveal_lag epochs ago
            if len(weight_history) >= commit_reveal_lag:
                stale_matrix = weight_history[-commit_reveal_lag]
                copied = stale_matrix[target_uid].copy()
                jitter = rng.normal(0.0, 0.003, size=m_count)
                copied = np.clip(copied + jitter, 0.0, None)
                weights[i] = copied / copied.sum() if copied.sum() > 0 else np.ones(m_count) / m_count
            else:
                # Before first reveal window opens, copier has no weights to copy
                weights[i] = np.ones(m_count, dtype=np.float64) / m_count

    return weights
