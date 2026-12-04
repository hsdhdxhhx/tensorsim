"""Configuration schemas for TensorSim subnet simulations and adversarial scenarios."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator


ValidatorStrategy = Literal[
    "honest",
    "weight_copier",
    "colluding",
    "lazy_uniform",
    "noisy",
]

MinerStrategy = Literal[
    "honest",
    "colluding",
    "sybil",
    "degrading",
]


class SubnetConfig(BaseModel):
    """Hyperparameters governing the simulated Bittensor subnet and Yuma Consensus."""

    netuid: int = Field(default=42, ge=1, description="Simulated subnet NetUID")
    name: str = Field(default="TensorSim-TestSubnet", description="Human-readable subnet name")
    kappa: float = Field(
        default=0.5,
        gt=0.0,
        lt=1.0,
        description="Yuma Consensus stake-weighted clipping threshold (kappa)",
    )
    alpha: float = Field(
        default=0.1,
        gt=0.0,
        le=1.0,
        description="Bond EMA learning rate (higher = faster bond adaptation)",
    )
    liquid_alpha_enabled: bool = Field(
        default=False,
        description="Enable Bittensor Liquid Alpha dynamic bond EMA",
    )
    alpha_low: float = Field(
        default=0.05,
        gt=0.0,
        le=1.0,
        description="Minimum alpha when Liquid Alpha is enabled",
    )
    alpha_high: float = Field(
        default=0.35,
        gt=0.0,
        le=1.0,
        description="Maximum alpha when Liquid Alpha is enabled",
    )
    bonds_penalty: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Penalty weight on out-of-consensus weights when computing bonds (1.0 = full clip)",
    )
    commit_reveal_enabled: bool = Field(
        default=False,
        description="Enable Commit-Reveal weights to prevent real-time weight copying",
    )
    commit_reveal_lag: int = Field(
        default=4,
        ge=1,
        le=20,
        description="Number of epochs delayed before weights become visible when Commit-Reveal is active",
    )
    emission_per_tempo: float = Field(
        default=1.0,
        gt=0.0,
        description="Total TAO emitted per tempo/epoch across the subnet",
    )
    owner_cut: float = Field(
        default=0.18,
        ge=0.0,
        le=0.5,
        description="Subnet owner emission cut (default 18% per Bittensor protocol)",
    )
    miner_share: float = Field(
        default=0.41,
        ge=0.0,
        le=1.0,
        description="Fraction of total emission allocated to miners (default 41%)",
    )
    validator_share: float = Field(
        default=0.41,
        ge=0.0,
        le=1.0,
        description="Fraction of total emission allocated to validators (default 41%)",
    )
    min_stake_threshold: float = Field(
        default=1000.0,
        ge=0.0,
        description="Minimum stake required for a validator to set weights",
    )
    miner_quality_drift: float = Field(
        default=0.08,
        ge=0.0,
        le=0.5,
        description="Per-epoch random drift in true miner quality (models dynamic task performance)",
    )
    evaluation_noise: float = Field(
        default=0.05,
        ge=0.0,
        le=0.5,
        description="Honest validator measurement noise standard deviation",
    )

    @model_validator(mode="after")
    def validate_splits(self) -> "SubnetConfig":
        total = self.owner_cut + self.miner_share + self.validator_share
        if abs(total - 1.0) > 1e-3:
            raise ValueError(
                f"owner_cut + miner_share + validator_share must sum to 1.0, got {total:.4f}"
            )
        if self.alpha_low > self.alpha_high:
            raise ValueError("alpha_low must be <= alpha_high")
        return self


class ValidatorSpec(BaseModel):
    """Specification for a validator agent in the simulation."""

    uid: int = Field(ge=0)
    name: str
    stake: float = Field(gt=0.0, description="Validator TAO stake")
    strategy: ValidatorStrategy = "honest"
    dropout_prob: float = Field(default=0.0, ge=0.0, le=0.95)
    copy_target_uid: Optional[int] = Field(
        default=None,
        description="Target validator UID for weight_copier strategy (None = highest stake honest)",
    )
    collusion_target_uids: list[int] = Field(
        default_factory=list,
        description="Miner UIDs boosted by a colluding validator",
    )
    noise_level: float = Field(default=0.05, ge=0.0, le=1.0)


class MinerSpec(BaseModel):
    """Specification for a miner agent in the simulation."""

    uid: int = Field(ge=0)
    name: str
    base_quality: float = Field(
        ge=0.0,
        le=1.0,
        description="Intrinsic task quality / score of the miner in [0, 1]",
    )
    strategy: MinerStrategy = "honest"
    dropout_prob: float = Field(default=0.0, ge=0.0, le=0.95)
    sybil_group: Optional[str] = Field(
        default=None,
        description="Identifier linking Sybil identities controlled by the same operator",
    )


class AttackConfig(BaseModel):
    """High-level scenario attack parameters used to generate or modify participants."""

    scenario_name: str = "baseline"
    description: str = "Honest baseline subnet with no adversarial actors."
    num_honest_validators: int = Field(default=8, ge=1, le=64)
    num_honest_miners: int = Field(default=16, ge=2, le=256)
    num_weight_copiers: int = Field(default=0, ge=0, le=32)
    weight_copier_stake_share: float = Field(
        default=0.20,
        ge=0.0,
        le=0.80,
        description="Fraction of total validator stake held by weight copiers",
    )
    num_colluding_validators: int = Field(default=0, ge=0, le=32)
    colluding_stake_share: float = Field(
        default=0.25,
        ge=0.0,
        le=0.80,
        description="Fraction of total validator stake held by the colluding cartel",
    )
    num_colluding_miners: int = Field(default=0, ge=0, le=32)
    colluding_miner_quality: float = Field(default=0.15, ge=0.0, le=1.0)
    num_sybil_miners: int = Field(default=0, ge=0, le=64)
    sybil_miner_quality: float = Field(default=0.12, ge=0.0, le=1.0)
    network_dropout_rate: float = Field(
        default=0.0,
        ge=0.0,
        le=0.75,
        description="Probability of validator/miner timeout per epoch under network stress",
    )


class SimulationConfig(BaseModel):
    """Complete simulation configuration."""

    epochs: int = Field(default=40, ge=5, le=500, description="Number of epochs/tempos to simulate")
    seed: int = Field(default=42, description="Deterministic RNG seed for reproducibility")
    subnet: SubnetConfig = Field(default_factory=SubnetConfig)
    attack: AttackConfig = Field(default_factory=AttackConfig)
    validators: Optional[list[ValidatorSpec]] = None
    miners: Optional[list[MinerSpec]] = None
