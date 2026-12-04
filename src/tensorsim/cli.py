"""Rich CLI for TensorSim: run simulations, compare defenses, sweep parameters, and launch dashboard."""

from __future__ import annotations

import json
from pathlib import Path
import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from tensorsim.report import generate_markdown_report
from tensorsim.simulator import (
    SimulationRunner,
    compare_defenses,
    list_preset_scenarios,
    load_preset_scenario,
    sweep_parameter,
)

console = Console()


@click.group()
@click.version_option(version="0.1.0", prog_name="tensorsim")
def main() -> None:
    """TensorSim — Bittensor Subnet Incentive Simulator & Adversarial Stress-Testing CLI."""


@main.command("list-scenarios")
def cmd_list_scenarios() -> None:
    """List all built-in adversarial & stress-test scenarios."""
    table = Table(title="TensorSim Built-in Scenarios", show_lines=True)
    table.add_column("Scenario ID", style="cyan bold")
    table.add_column("Subnet Name", style="magenta")
    table.add_column("Epochs", justify="right")
    table.add_column("Description")

    for s in list_preset_scenarios():
        table.add_row(s["id"], s["name"], str(s["epochs"]), s["description"])

    console.print(table)


@main.command("run")
@click.option("--scenario", "-s", default="weight_copying", help="Preset scenario ID or path to YAML config.")
@click.option("--epochs", "-e", type=int, default=None, help="Override number of epochs.")
@click.option("--kappa", type=float, default=None, help="Override Yuma kappa threshold.")
@click.option("--commit-reveal/--no-commit-reveal", default=None, help="Toggle Commit-Reveal weights.")
@click.option("--liquid-alpha/--no-liquid-alpha", default=None, help="Toggle Liquid Alpha.")
@click.option("--seed", type=int, default=None, help="Override random seed.")
@click.option("--output-json", type=click.Path(), default=None, help="Write full JSON telemetry to file.")
@click.option("--output-md", type=click.Path(), default=None, help="Write Markdown audit report to file.")
def cmd_run(
    scenario: str,
    epochs: int | None,
    kappa: float | None,
    commit_reveal: bool | None,
    liquid_alpha: bool | None,
    seed: int | None,
    output_json: str | None,
    output_md: str | None,
) -> None:
    """Run a single subnet simulation and display the security audit."""
    cfg = load_preset_scenario(scenario)
    if epochs is not None:
        cfg.epochs = epochs
    if kappa is not None:
        cfg.subnet.kappa = kappa
    if commit_reveal is not None:
        cfg.subnet.commit_reveal_enabled = commit_reveal
    if liquid_alpha is not None:
        cfg.subnet.liquid_alpha_enabled = liquid_alpha
    if seed is not None:
        cfg.seed = seed

    result = SimulationRunner(cfg).run()
    audit = result["audit"]

    grade_color = "green" if audit["security_score"] >= 80 else ("yellow" if audit["security_score"] >= 60 else "red")
    console.print(
        Panel.fit(
            f"[bold]Subnet:[/bold] {cfg.subnet.name} (NetUID {cfg.subnet.netuid})\n"
            f"[bold]Scenario:[/bold] {cfg.attack.scenario_name} | [bold]Epochs:[/bold] {cfg.epochs}\n"
            f"[bold]Defenses:[/bold] Commit-Reveal={cfg.subnet.commit_reveal_enabled} | Liquid-Alpha={cfg.subnet.liquid_alpha_enabled}\n"
            f"[bold]Security Score:[/bold] [{grade_color} bold]{audit['security_score']} / 100 (Grade {audit['grade']})[/{grade_color} bold]",
            title="TensorSim Audit Summary",
            border_style=grade_color,
        )
    )

    metrics_table = Table(title="Key Metrics")
    metrics_table.add_column("Metric", style="cyan")
    metrics_table.add_column("Value", justify="right", style="bold")
    metrics_table.add_row("Quality-Emission Correlation", f"{audit['quality_emission_correlation']:.4f}")
    metrics_table.add_row("Weight Copier ROI Ratio", f"{audit['weight_copier_roi_ratio']:.3f}x")
    metrics_table.add_row("Collusion Cartel Lift Ratio", f"{audit['collusion_lift_ratio']:.3f}x")
    metrics_table.add_row("Sybil Miner Emission Share", f"{audit['sybil_emission_share'] * 100:.2f}%")
    metrics_table.add_row("Miner Emission Gini", f"{audit['miner_emission_gini']:.4f}")
    metrics_table.add_row("Validator Nakamoto Coeff.", str(audit["validator_nakamoto_coefficient"]))
    console.print(metrics_table)

    for f in audit["findings"]:
        color = "green" if f["severity"] == "PASS" else ("yellow" if f["severity"] == "MEDIUM" else "red")
        console.print(f"[{color}][{f['severity']}][/{color}] [bold]{f['category']}:[/bold] {f['message']}")

    if output_json:
        Path(output_json).write_text(json.dumps(result, indent=2), encoding="utf-8")
        console.print(f"\n[green]Saved JSON telemetry to {output_json}[/green]")
    if output_md:
        Path(output_md).write_text(generate_markdown_report(result), encoding="utf-8")
        console.print(f"[green]Saved Markdown report to {output_md}[/green]")


@main.command("compare")
@click.option("--scenario", "-s", default="weight_copying", help="Scenario ID or YAML path.")
def cmd_compare(scenario: str) -> None:
    """A/B test Unprotected vs Protected (Commit-Reveal + Liquid Alpha) on a scenario."""
    cfg = load_preset_scenario(scenario)
    comp = compare_defenses(cfg)

    off = comp["unprotected"]["audit"]
    on = comp["protected"]["audit"]
    delta = comp["delta"]

    table = Table(title=f"Defense A/B Comparison — {scenario}")
    table.add_column("Metric", style="cyan")
    table.add_column("Unprotected (OFF)", justify="right", style="red")
    table.add_column("Protected (CR + LA)", justify="right", style="green")
    table.add_column("Delta", justify="right", style="bold")

    table.add_row(
        "Security Score",
        f"{off['security_score']} ({off['grade']})",
        f"{on['security_score']} ({on['grade']})",
        f"{delta['security_score_gain']:+.1f}",
    )
    table.add_row(
        "Weight Copier ROI Ratio",
        f"{off['weight_copier_roi_ratio']:.3f}x",
        f"{on['weight_copier_roi_ratio']:.3f}x",
        f"{-delta['copier_roi_reduction']:+.3f}x",
    )
    table.add_row(
        "Quality-Emission Corr.",
        f"{off['quality_emission_correlation']:.4f}",
        f"{on['quality_emission_correlation']:.4f}",
        f"{delta['quality_correlation_gain']:+.4f}",
    )
    table.add_row(
        "Adversarial Val Share",
        f"{off['adversarial_validator_emission_share'] * 100:.2f}%",
        f"{on['adversarial_validator_emission_share'] * 100:.2f}%",
        f"{-delta['adversarial_val_share_reduction'] * 100:+.2f}%",
    )
    console.print(table)


@main.command("sweep")
@click.option("--scenario", "-s", default="collusion_cartel", help="Scenario ID or YAML path.")
@click.option("--param", "-p", default="kappa", help="SubnetConfig parameter to sweep (e.g., kappa, alpha).")
@click.option("--values", "-v", default="0.3,0.4,0.5,0.6,0.7", help="Comma-separated values to sweep.")
def cmd_sweep(scenario: str, param: str, values: str) -> None:
    """Sweep a Yuma Consensus hyperparameter across values to find optimal tuning."""
    cfg = load_preset_scenario(scenario)
    vals = [float(x.strip()) for x in values.split(",") if x.strip()]
    rows = sweep_parameter(cfg, param, vals)

    table = Table(title=f"Hyperparameter Sweep: {param} on {scenario}")
    table.add_column(param, justify="right", style="cyan bold")
    table.add_column("Score", justify="right")
    table.add_column("Grade", justify="center")
    table.add_column("Quality Corr", justify="right")
    table.add_column("Copier ROI", justify="right")
    table.add_column("Collusion Lift", justify="right")

    for r in rows:
        table.add_row(
            str(r["value"]),
            f"{r['security_score']:.1f}",
            r["grade"],
            f"{r['quality_correlation']:.4f}",
            f"{r['copier_roi_ratio']:.3f}x",
            f"{r['collusion_lift_ratio']:.3f}x",
        )
    console.print(table)


@main.command("ui")
@click.option("--host", default="127.0.0.1", help="Host address to bind.")
@click.option("--port", default=8000, type=int, help="Port to bind.")
def cmd_ui(host: str, port: int) -> None:
    """Launch the TensorSim Interactive Analytics Dashboard & REST API."""
    import uvicorn

    console.print(
        Panel.fit(
            f"[bold cyan]TensorSim Dashboard[/bold cyan] starting at [bold green]http://{host}:{port}[/bold green]\n"
            f"API Docs: [underline]http://{host}:{port}/docs[/underline]",
            border_style="cyan",
        )
    )
    uvicorn.run("tensorsim.server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
