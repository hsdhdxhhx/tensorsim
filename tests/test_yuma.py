"""Unit tests for the Yuma Consensus mathematical engine."""

from __future__ import annotations

import unittest
import numpy as np

from tensorsim.config import SubnetConfig
from tensorsim.yuma import YumaConsensusEngine


class TestYumaConsensusEngine(unittest.TestCase):
    def test_emission_conservation(self) -> None:
        cfg = SubnetConfig(emission_per_tempo=2.5, owner_cut=0.18, miner_share=0.41, validator_share=0.41)
        engine = YumaConsensusEngine(cfg, num_validators=4, num_miners=5)
        stakes = np.array([40000.0, 30000.0, 20000.0, 10000.0])
        weights = np.array([
            [0.4, 0.3, 0.2, 0.1, 0.0],
            [0.35, 0.35, 0.2, 0.05, 0.05],
            [0.5, 0.2, 0.2, 0.1, 0.0],
            [0.2, 0.2, 0.2, 0.2, 0.2],
        ])

        res = engine.step(epoch=0, stakes=stakes, weights=weights)
        total_out = res.owner_emission + float(res.miner_emissions.sum()) + float(res.validator_emissions.sum())
        self.assertAlmostEqual(total_out, 2.5, places=6)
        self.assertAlmostEqual(float(res.incentive.sum()), 1.0, places=6)
        self.assertAlmostEqual(float(res.dividends.sum()), 1.0, places=6)

    def test_kappa_clipping_neutralizes_minority_collusion(self) -> None:
        """A 30% stake cartel boosting miner 4 to 1.0 must be clipped to 0.0 when kappa=0.5."""
        cfg = SubnetConfig(kappa=0.5, alpha=0.2, bonds_penalty=1.0)
        engine = YumaConsensusEngine(cfg, num_validators=3, num_miners=5)
        stakes = np.array([40000.0, 30000.0, 30000.0])  # V2 has 30% stake (< kappa=0.5)
        weights = np.array([
            [0.5, 0.3, 0.2, 0.0, 0.0],  # Honest V0 (40%)
            [0.4, 0.4, 0.2, 0.0, 0.0],  # Honest V1 (30%)
            [0.0, 0.0, 0.0, 0.0, 1.0],  # Colluding V2 (30%) pushing miner 4
        ])

        res = engine.step(epoch=0, stakes=stakes, weights=weights)
        # Consensus for miner 4 should be 0.0 since only 30% < 50% stake assigns > 0
        self.assertAlmostEqual(float(res.consensus[4]), 0.0, places=6)
        self.assertAlmostEqual(float(res.incentive[4]), 0.0, places=6)
        self.assertAlmostEqual(float(res.validator_trust[2]), 0.0, places=6)

    def test_liquid_alpha_adapts_bounds(self) -> None:
        cfg = SubnetConfig(liquid_alpha_enabled=True, alpha_low=0.05, alpha_high=0.40)
        engine = YumaConsensusEngine(cfg, num_validators=2, num_miners=2)
        weights = np.array([[0.8, 0.2], [0.1, 0.9]])
        consensus = np.array([0.8, 0.2])
        alpha_mat = engine._compute_effective_alpha(weights, consensus)
        self.assertTrue(np.all(alpha_mat >= 0.05))
        self.assertTrue(np.all(alpha_mat <= 0.40))
        # Aligned validator (row 0) should get higher alpha than divergent validator (row 1)
        self.assertGreater(float(alpha_mat[0, 0]), float(alpha_mat[1, 0]))


if __name__ == "__main__":
    unittest.main()
