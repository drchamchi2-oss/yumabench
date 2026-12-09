"""
yumabench.sim — a multi-epoch sandbox on top of the faithful epoch engine.

A subnet designer's real question is not "what does one epoch pay?" but "who
wins if I launch this mechanism, and what does an adversary earn by attacking
it?".  The simulator models:

  * miners with a quality level and a per-epoch cost (honest, copier, sybil,
    colluding insider),
  * validators with stake and a scoring strategy (honest, consensus-copier,
    lazy, collusion ring),
  * registration / deregistration (pruning of the lowest incentive when the
    subnet is full, which is exactly how Sybil churn is priced on Bittensor),
  * emission accounting (miner / validator / owner split),
  * alternative miner-side mechanisms layered on top of Yuma's consensus.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .core import emission_split, run_epoch

# --------------------------------------------------------------------------
# agents
# --------------------------------------------------------------------------


@dataclass
class Miner:
    quality: float                 # true quality in [0, 1]
    kind: str = "honest"           # honest | copier | sybil | insider
    cost: float = 1.0              # per-epoch cost (compute + power), arbitrary units
    registered_epoch: int = 0
    uid: int | None = None
    copies: int | None = None      # for copiers: uid copied

    @property
    def attacking(self) -> bool:
        return self.kind in ("copier", "sybil", "insider")


@dataclass
class Validator:
    stake: float
    kind: str = "honest"           # honest | copier | lazy | ring
    noise: float = 0.05
    target: int | None = None      # ring: uid of the miner being pushed
    uid: int | None = None


@dataclass
class Scenario:
    name: str
    miners: list[Miner]
    validators: list[Validator]
    kappa: float = 0.5
    bonds_moving_average: float = 0.9
    max_uids: int = 256
    emission_per_epoch: float = 1.0
    owner_cut: float = 0.18
    registration_burn: float = 0.5      # TAO, price of a sybil registration
    epochs: int = 30
    mechanism: str = "yuma"
    mechanism_param: float = 0.5
    seed: int = 7


# --------------------------------------------------------------------------
# mechanisms (miner-side reward transforms on top of Yuma)
# --------------------------------------------------------------------------


def apply_mechanism(name: str, param: float, clipped, stake, ranks):
    r = np.array(ranks, dtype=np.float64)
    if name == "yuma":
        return r
    if name == "topk":
        k = max(1, int(round(param * len(r))))
        keep = np.zeros_like(r)
        idx = np.argsort(-r)[:k]
        keep[idx] = r[idx]
        return keep
    if name == "concave":
        # flatten rewards: r^p with p<1 reduces the winner-takes-all gap
        return np.power(np.clip(r, 0, None), max(0.05, param))
    if name == "threshold":
        # pay nobody below `param` share of the total score
        total = r.sum()
        if total <= 0:
            return r
        mask = r / total >= param
        return np.where(mask, r, 0.0)
    if name == "quadratic":
        return np.power(np.clip(r, 0, None), 2.0)
    raise ValueError(f"unknown mechanism {name!r}")


# --------------------------------------------------------------------------
# weight construction
# --------------------------------------------------------------------------


def _weights_from_quality(scn: Scenario, rng: np.random.Generator, prev_consensus, prev_bonds):
    n = len(scn.miners)
    nv = len(scn.validators)
    W = np.zeros((nv, n))
    best = int(np.argmax([m.quality for m in scn.miners])) if n else 0

    for i, v in enumerate(scn.validators):
        if v.kind == "copier" and prev_consensus is not None:
            # copy the consensus vector of the previous epoch, exactly the strategy
            # that makes Yuma weight-copying profitable for validators
            W[i] = prev_consensus[:n]
        elif v.kind == "lazy":
            W[i] = np.ones(n)
        elif v.kind == "ring":
            W[i] = np.zeros(n)
            if v.target is not None and v.target < n:
                W[i, v.target] = 1.0
        else:  # honest
            q = np.array([m.quality for m in scn.miners])
            noisy = np.clip(q + rng.normal(0, v.noise, n), 0, 1)
            noisy = np.where(q > 0.15, noisy, 0.0)
            W[i] = noisy
    # row-normalise like the chain does (all zeros stays zero)
    s = W.sum(axis=1, keepdims=True)
    W = np.divide(W, s, out=np.zeros_like(W), where=s > 0)
    return W


def _stake_vector(scn: Scenario) -> np.ndarray:
    n = len(scn.miners) + len(scn.validators)
    stake = np.zeros(n)
    for m in scn.miners:
        stake[m.uid] = 0.0
    for v in scn.validators:
        stake[v.uid] = v.stake
    return stake


def _permits(scn: Scenario) -> np.ndarray:
    p = np.zeros(len(scn.miners) + len(scn.validators))
    for v in scn.validators:
        p[v.uid] = 1.0
    return p


# --------------------------------------------------------------------------
# metrics
# --------------------------------------------------------------------------


def gini(x: np.ndarray) -> float:
    x = np.sort(np.asarray(x, dtype=np.float64))
    if x.size == 0 or x.sum() == 0:
        return 0.0
    n = x.size
    cum = np.cumsum(x)
    return float((n + 1 - 2 * np.sum(cum) / cum[-1]) / n)


def herfindahl(x: np.ndarray) -> float:
    s = np.asarray(x, dtype=np.float64)
    tot = s.sum()
    if tot <= 0:
        return 0.0
    s = s / tot
    return float(np.sum(s ** 2))


# --------------------------------------------------------------------------
# the loop
# --------------------------------------------------------------------------


def run(scn: Scenario) -> dict:
    rng = np.random.default_rng(scn.seed)
    n = len(scn.miners)
    for i, m in enumerate(scn.miners):
        m.uid = i
    for j, v in enumerate(scn.validators):
        v.uid = n + j

    total = n + len(scn.validators)
    bonds = None
    prev_consensus = None
    history = []
    attacker_earned = 0.0
    attacker_cost = 0.0
    honest_earned = 0.0
    honest_cost = 0.0

    for epoch in range(scn.epochs):
        W = np.zeros((total, total))
        rows = _weights_from_quality(scn, rng, prev_consensus, bonds)
        for j, v in enumerate(scn.validators):
            W[v.uid, :n] = rows[j]
        stake = _stake_vector(scn)
        permits = _permits(scn)

        res = run_epoch(
            W,
            stake,
            permits,
            kappa=scn.kappa,
            bonds=bonds,
            bonds_moving_average=scn.bonds_moving_average,
            mechanism=lambda c, s, r: apply_mechanism(scn.mechanism, scn.mechanism_param, c, s, r),
        )
        bonds = res.bonds
        prev_consensus = res.consensus

        miner_em, val_em, owner_em = emission_split(
            res.incentive, res.dividend, scn.emission_per_epoch, scn.owner_cut
        )

        # accounting
        for i, m in enumerate(scn.miners):
            e = float(miner_em[i])
            if m.attacking:
                attacker_earned += e
                if epoch >= m.registered_epoch:
                    attacker_cost += m.cost
            else:
                honest_earned += e
                honest_cost += m.cost

        nz = [i for i in range(n) if miner_em[i] > 0]
        top = max(nz, key=lambda i: miner_em[i]) if nz else None
        history.append(
            {
                "epoch": epoch,
                "miner_emission": miner_em[:n].tolist(),
                "validator_emission": val_em[len(scn.miners):].tolist(),
                "owner_emission": float(owner_em),
                "gini_miners": gini(miner_em[:n]),
                "hhi_miners": herfindahl(miner_em[:n]),
                "top1_share": float(miner_em[top] / max(1e-12, miner_em[:n].sum())) if top is not None else 0.0,
                "honest_share": float(sum(miner_em[i] for i in range(n) if not scn.miners[i].attacking)
                                      / max(1e-12, miner_em[:n].sum())),
                "attacker_share": float(sum(miner_em[i] for i in range(n) if scn.miners[i].attacking)
                                        / max(1e-12, miner_em[:n].sum())),
                "active_miners": len(nz),
                "validator_copier_share": _share(val_em[len(scn.miners):],
                                                 [v.kind in ("copier", "lazy") for v in scn.validators]),
                "validator_attacker_share": _share(val_em[len(scn.miners):],
                                                   [v.kind in ("copier", "lazy", "ring") for v in scn.validators]),
                "copier_stake_advantage": _copier_advantage(scn, val_em[len(scn.miners):]),
            }
        )

        # stake drift: validators compound dividends, miners' stake is delegated away
        # validators that out-earn attract delegation: stake grows with dividends
        for j, v in enumerate(scn.validators):
            v.stake *= 1.0 + 0.5 * float(val_em[len(scn.miners) + j])

        if n > scn.max_uids:
            break

    summary = {
        "scenario": scn.name,
        "mechanism": scn.mechanism,
        "mechanism_param": scn.mechanism_param,
        "epochs": len(history),
        "attacker_earned": attacker_earned,
        "attacker_cost": attacker_cost,
        "attacker_roi": (attacker_earned / attacker_cost) if attacker_cost > 0 else 0.0,
        "has_attacker": attacker_cost > 0,
        "honest_earned": honest_earned,
        "honest_cost": honest_cost,
        "honest_roi": (honest_earned / honest_cost) if honest_cost > 0 else float("inf"),
        "final_gini": history[-1]["gini_miners"] if history else 0.0,
        "final_top1_share": history[-1]["top1_share"] if history else 0.0,
        "final_attacker_share": history[-1]["attacker_share"] if history else 0.0,
        "final_active_miners": history[-1]["active_miners"] if history else 0,
        "validator_copier_share": float(np.mean([h["validator_copier_share"] for h in history])) if history else 0.0,
        "validator_attacker_share": float(np.mean([h["validator_attacker_share"] for h in history])) if history else 0.0,
        "copier_stake_advantage": float(np.mean([h.get("copier_stake_advantage", 0.0) for h in history])) if history else 0.0,
    }
    # a population with no adversary cannot fail incentive compatibility
    summary["ic_ok"] = (not summary["has_attacker"]) or summary["honest_roi"] >= summary["attacker_roi"]
    return {"summary": summary, "history": history}


def compare(scn: Scenario, mechanisms=("yuma", "topk", "concave", "threshold"),
            params: dict | None = None) -> list[dict]:
    """Run the same scenario under several mechanisms and return their summaries.

    This is the call a designer makes before deploying: which reward transform
    keeps an attacker from out-earning an honest miner at the same cost?
    """
    params = params or {"yuma": 0.0, "topk": 0.25, "concave": 0.5, "threshold": 0.02}
    rows = []
    for mech in mechanisms:
        scn.mechanism = mech
        scn.mechanism_param = params.get(mech, 0.5)
        out = run(scn)
        rows.append(out["summary"])
    return rows


def _copier_advantage(scn: Scenario, validator_emission) -> float:
    """Dividend per unit of stake, copiers over honest validators (0 = parity).

    The number that matters for a validator deciding whether to evaluate miners
    or to copy consensus: if it is positive, copying pays better than working.
    """
    cop_d = cop_s = hon_d = hon_s = 0.0
    for j, v in enumerate(scn.validators):
        e = float(validator_emission[j]) if j < len(validator_emission) else 0.0
        if v.kind in ("copier", "lazy"):
            cop_d += e
            cop_s += v.stake
        elif v.kind == "honest":
            hon_d += e
            hon_s += v.stake
    if cop_s <= 0 or hon_s <= 0 or cop_d <= 0:
        return 0.0
    return (cop_d / cop_s) / (hon_d / hon_s) - 1.0


def _share(values, mask) -> float:
    v = np.asarray(values, dtype=np.float64)
    if v.sum() <= 0:
        return 0.0
    return float(sum(v[i] for i in range(len(v)) if i < len(mask) and mask[i]) / v.sum())
