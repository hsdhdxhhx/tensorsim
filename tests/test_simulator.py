"""Integration tests for TensorSim scenarios, defense comparisons, and parameter sweeps."""

from __future__ import annotations

import unittest

from tensorsim.report import generate_markdown_report
from tensorsim.simulator import (
    SimulationRunner,
    compare_defenses,
    list_preset_scenarios,
    load_preset_scenario,
    sweep_parameter,
)


class TestSimulator(unittest.TestCase):
    def test_all_preset_scenarios_run_cleanly(self) -> None:
        presets = list_preset_scenarios()
        self.assertGreaterEqual(len(presets), 5)
        for item in presets:
            cfg = load_preset_scenario(item["id"])
            cfg.epochs = 15
            out = SimulationRunner(cfg).run()
            self.assertEqual(len(out["timeline"]), 15)
            self.assertIn("security_score", out["audit"])
            self.assertGreaterEqual(out["audit"]["security_score"], 0.0)
            self.assertLessEqual(out["audit"]["security_score"], 100.0)

    def test_commit_reveal_reduces_weight_copier_roi(self) -> None:
        cfg = load_preset_scenario("weight_copying")
        cfg.epochs = 35
        comp = compare_defenses(cfg)
        roi_off = comp["unprotected"]["audit"]["weight_copier_roi_ratio"]
        roi_on = comp["protected"]["audit"]["weight_copier_roi_ratio"]
        self.assertGreater(roi_off, roi_on)

    def test_parameter_sweep_kappa(self) -> None:
        cfg = load_preset_scenario("collusion_cartel")
        cfg.epochs = 20
        rows = sweep_parameter(cfg, "kappa", [0.3, 0.5, 0.7])
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["value"], 0.3)

    def test_markdown_report_generation(self) -> None:
        cfg = load_preset_scenario("baseline")
        cfg.epochs = 10
        out = SimulationRunner(cfg).run()
        md = generate_markdown_report(out)
        self.assertIn("# TensorSim Incentive Security Audit Report", md)
        self.assertIn("Quality–Emission Correlation", md)


if __name__ == "__main__":
    unittest.main()
