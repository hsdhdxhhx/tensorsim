"""Security, decentralization, and economic health metrics for TensorSim."""

from __future__ import annotations

import numpy as np

from tensorsim.config import MinerSpec, ValidatorSpec
from tensorsim.yuma import YumaEpochResult


def gini_coefficient(values: np.ndarray) -> float:
    """Compute Gini coefficient in [0, 1] (0 = perfectly equal, 1 = maximal concentration)."""
    arr = np.asarray(values, dtype=np.float64)
    arr = arr[arr >= 0]
    if arr.size == 0 or arr.sum() <= 0:
        return 0.0
    sorted_arr = np.sort(arr)
    n = sorted_arr.size
    idx = np.arange(1, n + 1)
    return float((2.0 * np.sum(idx * sorted_arr)) / (n * np.sum(sorted_arr)) - (n + 1.0) / n)


def nakamoto_coefficient(stakes: np.ndarray, threshold: float = 0.50) -> int:
    """Minimum number of top validators controlling >= threshold of total stake."""
    arr = np.sort(np.asarray(stakes, dtype=np.float64))[::-1]
    total = arr.sum()
    if total <= 0:
        return 0
    cum = np.cumsum(arr) / total
    return int(np.searchsorted(cum, threshold) + 1)


def safe_pearson(x: np.ndarray, y: np.ndarray) -> float:
    """Compute Pearson correlation coefficient safely without NaNs."""
    if x.size < 2 or np.std(x) < 1e-12 or np.std(y) < 1e-12:
        return 0.0
    corr = float(np.corrcoef(x, y)[0, 1])
    return 0.0 if np.isnan(corr) else corr


def compute_audit_summary(
    validators: list[ValidatorSpec],
    miners: list[MinerSpec],
    results: list[YumaEpochResult],
    quality_history: list[np.ndarray],
    commit_reveal_enabled: bool,
    liquid_alpha_enabled: bool,
) -> dict:
    """Aggregate multi-epoch simulation results into a comprehensive security & economic audit."""
    num_epochs = len(results)
    v_count = len(validators)
    m_count = len(miners)

    total_miner_em = np.zeros(m_count, dtype=np.float64)
    total_val_em = np.zeros(v_count, dtype=np.float64)
    total_owner_em = 0.0

    quality_correlations: list[float] = []
    honest_val_trusts: list[float] = []
    adv_val_trusts: list[float] = []

    honest_val_idx = [i for i, v in enumerate(validators) if v.strategy == "honest"]
    copier_val_idx = [i for i, v in enumerate(validators) if v.strategy == "weight_copier"]
    collude_val_idx = [i for i, v in enumerate(validators) if v.strategy == "colluding"]

    honest_miner_idx = [j for j, m in enumerate(miners) if m.strategy == "honest"]
    collude_miner_idx = [j for j, m in enumerate(miners) if m.strategy == "colluding"]
    sybil_miner_idx = [j for j, m in enumerate(miners) if m.strategy == "sybil"]

    for ep_idx, res in enumerate(results):
        total_miner_em += res.miner_emissions
        total_val_em += res.validator_emissions
        total_owner_em += res.owner_emission

        q = quality_history[ep_idx]
        quality_correlations.append(safe_pearson(q, res.incentive))
        if honest_val_idx:
            honest_val_trusts.append(float(np.mean(res.validator_trust[honest_val_idx])))
        adv_indices = copier_val_idx + collude_val_idx
        if adv_indices:
            adv_val_trusts.append(float(np.mean(res.validator_trust[adv_indices])))

    total_em = float(total_miner_em.sum() + total_val_em.sum() + total_owner_em)
    miner_pool_total = float(total_miner_em.sum())
    val_pool_total = float(total_val_em.sum())

    # Adversarial emission capture
    adv_miner_em = float(total_miner_em[collude_miner_idx].sum() + total_miner_em[sybil_miner_idx].sum())
    adv_val_em = float(total_val_em[copier_val_idx].sum() + total_val_em[collude_val_idx].sum())
    adv_miner_share = (adv_miner_em / miner_pool_total) if miner_pool_total > 0 else 0.0
    adv_val_share = (adv_val_em / val_pool_total) if val_pool_total > 0 else 0.0

    # Weight copier ROI efficiency vs honest validators (per TAO staked)
    stakes = np.array([v.stake for v in validators], dtype=np.float64)
    honest_stake = float(stakes[honest_val_idx].sum()) if honest_val_idx else 0.0
    honest_val_em = float(total_val_em[honest_val_idx].sum()) if honest_val_idx else 0.0
    honest_roi = (honest_val_em / honest_stake) if honest_stake > 0 else 0.0

    copier_roi_ratio = 0.0
    if copier_val_idx:
        copier_stake = float(stakes[copier_val_idx].sum())
        copier_em = float(total_val_em[copier_val_idx].sum())
        copier_roi = (copier_em / copier_stake) if copier_stake > 0 else 0.0
        copier_roi_ratio = (copier_roi / honest_roi) if honest_roi > 0 else 0.0

    # Collusion lift: average emission per colluding miner vs average honest miner
    collusion_lift = 0.0
    if collude_miner_idx and honest_miner_idx:
        avg_collude = float(np.mean(total_miner_em[collude_miner_idx]))
        avg_honest = float(np.mean(total_miner_em[honest_miner_idx]))
        collusion_lift = (avg_collude / avg_honest) if avg_honest > 0 else 0.0

    # Sybil capture ratio
    sybil_share = (
        float(total_miner_em[sybil_miner_idx].sum()) / miner_pool_total
        if sybil_miner_idx and miner_pool_total > 0
        else 0.0
    )

    avg_quality_corr = float(np.mean(quality_correlations)) if quality_correlations else 0.0
    miner_gini = gini_coefficient(total_miner_em)
    nakamoto = nakamoto_coefficient(stakes, 0.50)
    avg_honest_trust = float(np.mean(honest_val_trusts)) if honest_val_trusts else 0.0

    # Compute Security & Incentive Health Score (0 - 100)
    score = 100.0
    findings: list[dict[str, str]] = []

    # 1. Quality-Emission alignment penalty
    if avg_quality_corr < 0.75:
        penalty = min(30.0, (0.75 - avg_quality_corr) * 60.0)
        score -= penalty
        findings.append({
            "severity": "HIGH" if avg_quality_corr < 0.5 else "MEDIUM",
            "category": "Incentive Alignment",
            "message": f"Quality-to-emission correlation is {avg_quality_corr:.2f} (target >= 0.75). High-quality miners are under-rewarded.",
        })
    else:
        findings.append({
            "severity": "PASS",
            "category": "Incentive Alignment",
            "message": f"Strong quality-to-emission correlation ({avg_quality_corr:.2f}). Emissions accurately track miner performance.",
        })

    # 2. Weight copying vulnerability
    if copier_val_idx:
        if copier_roi_ratio >= 0.90:
            score -= 28.0
            findings.append({
                "severity": "CRITICAL",
                "category": "Weight Copying",
                "message": f"Weight copiers achieve {copier_roi_ratio:.2f}x the ROI of honest validators! Enable Commit-Reveal + Liquid Alpha to penalize stale weights.",
            })
        elif copier_roi_ratio >= 0.75:
            score -= 14.0
            findings.append({
                "severity": "MEDIUM",
                "category": "Weight Copying",
                "message": f"Weight copiers still retain {copier_roi_ratio:.2f}x honest ROI. Increase commit_reveal_lag or enable Liquid Alpha.",
            })
        else:
            findings.append({
                "severity": "PASS",
                "category": "Weight Copying",
                "message": f"Weight copying effectively suppressed (copier ROI = {copier_roi_ratio:.2f}x honest ROI).",
            })

    # 3. Collusion resistance
    if collude_miner_idx:
        if collusion_lift >= 0.80:
            score -= 30.0
            findings.append({
                "severity": "CRITICAL",
                "category": "Collusion Cartel",
                "message": f"Low-quality cartel miners earn {collusion_lift:.2f}x honest miner emissions! Cartel stake likely breached kappa clipping threshold.",
            })
        elif collusion_lift >= 0.30:
            score -= 12.0
            findings.append({
                "severity": "MEDIUM",
                "category": "Collusion Cartel",
                "message": f"Partial collusion leakage detected (cartel lift = {collusion_lift:.2f}x). Consider raising kappa or bonds_penalty.",
            })
        else:
            findings.append({
                "severity": "PASS",
                "category": "Collusion Cartel",
                "message": f"Yuma Consensus kappa-clipping neutralized cartel inflation (cartel lift = {collusion_lift:.2f}x).",
            })

    # 4. Sybil resistance
    if sybil_miner_idx:
        if sybil_share >= 0.15:
            score -= 20.0
            findings.append({
                "severity": "HIGH",
                "category": "Sybil Resistance",
                "message": f"Sybil miners captured {sybil_share * 100:.1f}% of miner emissions. Tighten scoring curve or registration burn.",
            })
        else:
            findings.append({
                "severity": "PASS",
                "category": "Sybil Resistance",
                "message": f"Sybil flood contained to {sybil_share * 100:.2f}% of miner emissions.",
            })

    # 5. Decentralization check
    if nakamoto <= 2 and v_count >= 5:
        score -= 8.0
        findings.append({
            "severity": "MEDIUM",
            "category": "Decentralization",
            "message": f"Low validator Nakamoto coefficient ({nakamoto}). Top validators can dominate consensus.",
        })

    score = float(np.clip(score, 0.0, 100.0))
    if score >= 90:
        grade = "A+"
    elif score >= 80:
        grade = "A"
    elif score >= 70:
        grade = "B"
    elif score >= 55:
        grade = "C"
    elif score >= 40:
        grade = "D"
    else:
        grade = "F"

    return {
        "security_score": round(score, 1),
        "grade": grade,
        "epochs": num_epochs,
        "total_tao_emitted": round(total_em, 4),
        "quality_emission_correlation": round(avg_quality_corr, 4),
        "adversarial_miner_emission_share": round(adv_miner_share, 4),
        "adversarial_validator_emission_share": round(adv_val_share, 4),
        "weight_copier_roi_ratio": round(copier_roi_ratio, 4),
        "collusion_lift_ratio": round(collusion_lift, 4),
        "sybil_emission_share": round(sybil_share, 4),
        "miner_emission_gini": round(miner_gini, 4),
        "validator_nakamoto_coefficient": nakamoto,
        "avg_honest_validator_trust": round(avg_honest_trust, 4),
        "defenses_active": {
            "commit_reveal": commit_reveal_enabled,
            "liquid_alpha": liquid_alpha_enabled,
        },
        "findings": findings,
    }
