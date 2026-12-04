"""Authentic Yuma Consensus mathematical engine for Bittensor subnet simulation.

Implements Bittensor Subtensor's Yuma Consensus epoch step:
- Stake-weighted kappa-median consensus clipping
- Pre-clip and post-clip miner ranks, server trust, and validator trust
- Bond penalty & exponential moving average (EMA) bond accumulation
- Optional Liquid Alpha dynamic bond adaptation
- Miner incentive, validator dividend, and TAO emission splits
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from tensorsim.config import SubnetConfig


@dataclass
class YumaEpochResult:
    """Outputs of a single Yuma Consensus epoch."""

    epoch: int
    active_validators: np.ndarray  # shape (V,) bool
    normalized_stake: np.ndarray  # shape (V,)
    raw_weights: np.ndarray  # shape (V, M)
    clipped_weights: np.ndarray  # shape (V, M)
    consensus: np.ndarray  # shape (M,)
    pre_ranks: np.ndarray  # shape (M,)
    ranks: np.ndarray  # shape (M,)
    incentive: np.ndarray  # shape (M,)
    miner_trust: np.ndarray  # shape (M,)
    validator_trust: np.ndarray  # shape (V,)
    bonds: np.ndarray  # shape (V, M)
    dividends: np.ndarray  # shape (V,)
    miner_emissions: np.ndarray  # shape (M,)
    validator_emissions: np.ndarray  # shape (V,)
    owner_emission: float


class YumaConsensusEngine:
    """Vectorized implementation of Bittensor's Yuma Consensus algorithm."""

    def __init__(self, config: SubnetConfig, num_validators: int, num_miners: int) -> None:
        self.config = config
        self.num_validators = num_validators
        self.num_miners = num_miners
        self.bonds = np.zeros((num_validators, num_miners), dtype=np.float64)

    @staticmethod
    def _weighted_kappa_median(weights_col: np.ndarray, stakes: np.ndarray, kappa: float) -> float:
        """Compute the stake-weighted kappa consensus threshold for a single miner.

        Finds the highest weight value w such that the cumulative normalized stake
        of validators assigning weight >= w is at least kappa.
        """
        if stakes.sum() <= 0.0:
            return 0.0
        order = np.argsort(-weights_col)  # descending
        sorted_w = weights_col[order]
        sorted_s = stakes[order]
        cum_s = np.cumsum(sorted_s)
        idx = int(np.searchsorted(cum_s, kappa, side="left"))
        idx = min(idx, len(sorted_w) - 1)
        return float(sorted_w[idx])

    def _compute_effective_alpha(
        self,
        weights: np.ndarray,
        consensus: np.ndarray,
    ) -> np.ndarray:
        """Return scalar or per-(validator, miner) alpha matrix for bond EMA.

        When Liquid Alpha is enabled, weights closely aligned with consensus adapt
        at alpha_high, while divergent weights adapt slowly at alpha_low.
        """
        if not self.config.liquid_alpha_enabled:
            return np.full_like(weights, self.config.alpha, dtype=np.float64)

        # Distance from consensus in [0, 1]
        diff = np.abs(weights - consensus[None, :])
        # Steep sigmoid centered at small divergence (0.05)
        # Closer to consensus -> higher responsiveness (alpha_high)
        # Divergent / stale weights -> damped responsiveness (alpha_low)
        steepness = 25.0
        alignment = 1.0 / (1.0 + np.exp(steepness * (diff - 0.05)))
        alpha_matrix = self.config.alpha_low + (
            self.config.alpha_high - self.config.alpha_low
        ) * alignment
        return np.clip(alpha_matrix, self.config.alpha_low, self.config.alpha_high)

    def step(
        self,
        epoch: int,
        stakes: np.ndarray,
        weights: np.ndarray,
        active_validators: np.ndarray | None = None,
    ) -> YumaEpochResult:
        """Execute one epoch of Yuma Consensus and update internal bond state."""
        v_count, m_count = weights.shape
        if v_count != self.num_validators or m_count != self.num_miners:
            raise ValueError(
                f"Expected weights shape ({self.num_validators}, {self.num_miners}), got {weights.shape}"
            )

        if active_validators is None:
            active_validators = np.ones(v_count, dtype=bool)
        else:
            active_validators = active_validators.astype(bool)

        # Enforce minimum stake threshold and active status
        effective_stakes = np.where(
            active_validators & (stakes >= self.config.min_stake_threshold),
            stakes,
            0.0,
        )
        stake_sum = float(effective_stakes.sum())
        if stake_sum > 0.0:
            norm_stake = effective_stakes / stake_sum
        else:
            norm_stake = np.zeros(v_count, dtype=np.float64)

        # Row-normalize weights for active validators
        clean_weights = np.clip(weights.astype(np.float64), 0.0, None)
        row_sums = clean_weights.sum(axis=1, keepdims=True)
        norm_weights = np.divide(
            clean_weights,
            row_sums,
            out=np.zeros_like(clean_weights),
            where=(row_sums > 0.0) & active_validators[:, None],
        )

        # 1. Pre-clip ranks
        pre_ranks = norm_stake @ norm_weights  # shape (M,)

        # 2. Stake-weighted kappa consensus per miner
        consensus = np.zeros(m_count, dtype=np.float64)
        for j in range(m_count):
            consensus[j] = self._weighted_kappa_median(
                norm_weights[:, j], norm_stake, self.config.kappa
            )

        # 3. Clipped weights & post-clip ranks
        clipped_weights = np.minimum(norm_weights, consensus[None, :])
        ranks = norm_stake @ clipped_weights  # shape (M,)

        rank_sum = float(ranks.sum())
        if rank_sum > 0.0:
            incentive = ranks / rank_sum
        else:
            incentive = np.zeros(m_count, dtype=np.float64)

        # 4. Miner trust & Validator trust
        miner_trust = np.divide(
            ranks,
            pre_ranks,
            out=np.zeros_like(ranks),
            where=pre_ranks > 1e-12,
        )
        validator_trust = clipped_weights.sum(axis=1)

        # 5. Instantaneous bonds with configurable bonds_penalty
        penalty = self.config.bonds_penalty
        bond_weights = (1.0 - penalty) * norm_weights + penalty * clipped_weights
        raw_bonds = norm_stake[:, None] * bond_weights
        col_sums = raw_bonds.sum(axis=0, keepdims=True)
        delta_bonds = np.divide(
            raw_bonds,
            col_sums,
            out=np.zeros_like(raw_bonds),
            where=col_sums > 1e-12,
        )

        # 6. EMA bond update (standard or Liquid Alpha)
        alpha_mat = self._compute_effective_alpha(norm_weights, consensus)
        if epoch == 0 and np.all(self.bonds == 0.0):
            self.bonds = delta_bonds.copy()
        else:
            self.bonds = alpha_mat * delta_bonds + (1.0 - alpha_mat) * self.bonds

        # 7. Validator dividends from bond * incentive
        raw_dividends = self.bonds @ incentive
        div_sum = float(raw_dividends.sum())
        if div_sum > 0.0:
            dividends = raw_dividends / div_sum
        else:
            dividends = np.zeros(v_count, dtype=np.float64)

        # 8. TAO Emission splits
        total_e = self.config.emission_per_tempo
        owner_emission = total_e * self.config.owner_cut
        miner_emissions = total_e * self.config.miner_share * incentive
        validator_emissions = total_e * self.config.validator_share * dividends

        return YumaEpochResult(
            epoch=epoch,
            active_validators=active_validators.copy(),
            normalized_stake=norm_stake,
            raw_weights=norm_weights,
            clipped_weights=clipped_weights,
            consensus=consensus,
            pre_ranks=pre_ranks,
            ranks=ranks,
            incentive=incentive,
            miner_trust=miner_trust,
            validator_trust=validator_trust,
            bonds=self.bonds.copy(),
            dividends=dividends,
            miner_emissions=miner_emissions,
            validator_emissions=validator_emissions,
            owner_emission=owner_emission,
        )
