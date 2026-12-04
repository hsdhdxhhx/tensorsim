"""Markdown and JSON security audit report generator for TensorSim."""

from __future__ import annotations

from typing import Any


def generate_markdown_report(sim_output: dict[str, Any]) -> str:
    """Render a publication-grade Markdown Incentive Security Audit Report."""
    cfg = sim_output["config"]
    subnet = cfg["subnet"]
    atk = cfg["attack"]
    audit = sim_output["audit"]

    lines = [
        f"# TensorSim Incentive Security Audit Report",
        "",
        f"**Subnet:** `{subnet['name']}` (NetUID `{subnet['netuid']}`)  ",
        f"**Scenario:** `{atk['scenario_name']}` — {atk['description']}  ",
        f"**Epochs Simulated:** `{audit['epochs']}` | **Total TAO Emitted:** `{audit['total_tao_emitted']} τ`  ",
        f"**Overall Security Score:** **`{audit['security_score']} / 100` (Grade `{audit['grade']}`)**",
        "",
        "## 1. Yuma Consensus Configuration",
        "",
        "| Parameter | Value |",
        "|---|---|",
        f"| Consensus Clipping (`kappa`) | `{subnet['kappa']}` |",
        f"| Bond EMA (`alpha`) | `{subnet['alpha']}` |",
        f"| Commit-Reveal Weights | `{'ENABLED (lag=' + str(subnet['commit_reveal_lag']) + ')' if subnet['commit_reveal_enabled'] else 'DISABLED'}` |",
        f"| Liquid Alpha | `{'ENABLED (' + str(subnet['alpha_low']) + ' - ' + str(subnet['alpha_high']) + ')' if subnet['liquid_alpha_enabled'] else 'DISABLED'}` |",
        f"| Bonds Penalty | `{subnet['bonds_penalty']}` |",
        "",
        "## 2. Key Economic & Security Metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Quality–Emission Correlation | `{audit['quality_emission_correlation']}` |",
        f"| Weight Copier ROI Ratio (vs Honest) | `{audit['weight_copier_roi_ratio']}x` |",
        f"| Collusion Cartel Lift Ratio | `{audit['collusion_lift_ratio']}x` |",
        f"| Sybil Miner Emission Share | `{audit['sybil_emission_share'] * 100:.2f}%` |",
        f"| Adversarial Miner Share | `{audit['adversarial_miner_emission_share'] * 100:.2f}%` |",
        f"| Adversarial Validator Share | `{audit['adversarial_validator_emission_share'] * 100:.2f}%` |",
        f"| Miner Emission Gini Coefficient | `{audit['miner_emission_gini']}` |",
        f"| Validator Nakamoto Coefficient | `{audit['validator_nakamoto_coefficient']}` |",
        "",
        "## 3. Diagnostic Findings",
        "",
    ]

    for f in audit["findings"]:
        lines.append(f"- **[{f['severity']}] {f['category']}:** {f['message']}")

    lines.extend([
        "",
        "## 4. Top Validators by Cumulative TAO",
        "",
        "| UID | Name | Strategy | Stake (τ) | Trust | Total TAO | τ / 1k Stake |",
        "|---:|---|---|---:|---:|---:|---:|",
    ])
    for v in sim_output["validators"][:10]:
        lines.append(
            f"| {v['uid']} | {v['name']} | `{v['strategy']}` | {v['stake']:.1f} | {v['trust']:.3f} | {v['total_tao']:.4f} | {v['tao_per_1k_stake']:.4f} |"
        )

    lines.extend([
        "",
        "## 5. Top Miners by Cumulative TAO",
        "",
        "| UID | Name | Strategy | Final Quality | Consensus | Incentive | Total TAO |",
        "|---:|---|---|---:|---:|---:|---:|",
    ])
    for m in sim_output["miners"][:10]:
        lines.append(
            f"| {m['uid']} | {m['name']} | `{m['strategy']}` | {m['final_quality']:.3f} | {m['consensus']:.4f} | {m['incentive']:.4f} | {m['total_tao']:.4f} |"
        )

    lines.append("")
    return "\n".join(lines)
