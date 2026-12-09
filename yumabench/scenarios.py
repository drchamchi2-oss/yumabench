"""
yumabench.scenarios — ready-made attack scenarios.

Each scenario is a fully specified population of miners and validators plus the
hyper-parameters to run it under.  They are small enough to read and argue about,
which is the point: a subnet designer should be able to point at the exact
adversary and say "this is what my mechanism does to it".
"""

from __future__ import annotations

import numpy as np

from .sim import Miner, Scenario, Validator


def _honest_miners(n: int, rng: np.random.Generator, cost: float = 1.0):
    return [Miner(quality=float(q), kind="honest", cost=cost)
            for q in np.clip(rng.normal(0.55, 0.18, n), 0.05, 0.99)]


def mainnet_like(seed: int = 7, n_miners: int = 40, n_validators: int = 10) -> Scenario:
    """A healthy subnet: honest miners, honest validators, no adversary."""
    rng = np.random.default_rng(seed)
    miners = _honest_miners(n_miners, rng)
    vals = [Validator(stake=float(s), kind="honest", noise=0.05)
            for s in np.clip(rng.lognormal(5.0, 0.8, n_validators), 100, None)]
    return Scenario(name="mainnet_like", miners=miners, validators=vals, seed=seed)


def consensus_copying(seed: int = 7, n_miners: int = 40, n_validators: int = 10,
                      copiers: int = 3) -> Scenario:
    """Validators copy last epoch's consensus instead of evaluating miners.

    On Bittensor, copying the consensus is a known dominant strategy for a
    validator that does not want to pay for evaluation: it cannot be clipped
    below consensus, so its dividends survive.  The scenario measures what that
    costs the miners who actually do the work.
    """
    scn = mainnet_like(seed, n_miners, n_validators)
    scn.name = "consensus_copying"
    import statistics
    for j in range(copiers):
        scn.validators[j].kind = "copier"
    med = statistics.median(v.stake for v in scn.validators)
    scn.validators.append(Validator(stake=med, kind="lazy"))
    return scn


def collusion_ring(seed: int = 7, n_miners: int = 40, n_validators: int = 10,
                   ring_stake: float = 6000.0) -> Scenario:
    """A ring of validators with enough stake to move the weighted median.

    The ring pushes one mediocre miner (`insider`) above consensus; every other
    validator's honest weight is then clipped *down* to the ring's inflated
    consensus, which is the mechanism Yuma is supposed to bound.
    """
    scn = mainnet_like(seed, n_miners, n_validators)
    scn.name = "collusion_ring"
    insider = Miner(quality=0.30, kind="insider", cost=1.0)
    scn.miners.append(insider)
    target = len(scn.miners) - 1
    for stake in (ring_stake / 3, ring_stake / 3, ring_stake / 3):
        scn.validators.append(Validator(stake=stake, kind="ring", target=target))
    return scn


def sybil_farm(seed: int = 7, n_miners: int = 40, n_validators: int = 10,
               sybils: int = 30) -> Scenario:
    """Cheap registrations that submit low-quality work.

    Priced by the registration burn: the scenario reports attacker ROI in
    emission-per-burn, so the designer can compare it with the real burn.
    """
    scn = mainnet_like(seed, n_miners, n_validators)
    scn.name = "sybil_farm"
    for _ in range(sybils):
        scn.miners.append(Miner(quality=0.12, kind="sybil", cost=0.15))
    return scn


def copier_miner(seed: int = 7, n_miners: int = 40, n_validators: int = 10,
                 copiers: int = 8) -> Scenario:
    """Miners that resubmit the best miner's answer.

    Modelled honestly: a copier's *observed quality* equals the best honest
    miner's, but it pays no R&D.  A mechanism that rewards observed quality
    alone cannot tell them apart, which is what commit-reveal and duplicate
    detection have to fix off-chain.
    """
    scn = mainnet_like(seed, n_miners, n_validators)
    scn.name = "copier_miner"
    best = max(m.quality for m in scn.miners)
    for _ in range(copiers):
        scn.miners.append(Miner(quality=best * 0.98, kind="copier", cost=0.2))
    return scn


def stake_capture(seed: int = 7, n_miners: int = 40, n_validators: int = 10) -> Scenario:
    """One validator holds more than 1 - kappa of the active stake.

    With stake-weighted medians, that validator alone sets consensus for every
    miner, so it can pay a single insider and starve everyone else.
    """
    scn = mainnet_like(seed, n_miners, n_validators)
    scn.name = "stake_capture"
    insider = Miner(quality=0.20, kind="insider", cost=1.0)
    scn.miners.append(insider)
    target = len(scn.miners) - 1
    whale = Validator(stake=1e6, kind="ring", target=target)
    scn.validators = [whale] + scn.validators[:4]
    return scn


ALL = {
    "mainnet_like": mainnet_like,
    "consensus_copying": consensus_copying,
    "collusion_ring": collusion_ring,
    "sybil_farm": sybil_farm,
    "copier_miner": copier_miner,
    "stake_capture": stake_capture,
}
