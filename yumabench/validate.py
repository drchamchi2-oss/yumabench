"""
yumabench.validate — recompute an epoch from a snapshot and score it against what
the chain actually stored for the last epoch.

This is the credibility check for the whole package: if the offline engine
reproduces the chain's Consensus / Incentive / Dividends vectors from the same
weights, stake and permits, then any experiment run on top of it is measuring the
real mechanism rather than an approximation of it.
"""

from __future__ import annotations

import numpy as np

from . import chain as chain_mod
from .core import run_epoch


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) != len(b) or len(a) < 2:
        return float("nan")
    ra = _rank(a)
    rb = _rank(b)
    if ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def _rank(x: np.ndarray) -> np.ndarray:
    order = np.argsort(x)
    ranks = np.empty_like(x, dtype=np.float64)
    ranks[order] = np.arange(len(x))
    return ranks


def validate(snap: dict, kappa: float | None = None) -> dict:
    n = int(snap["n"])
    hp = snap["hyperparameters"]
    kappa = float(kappa if kappa is not None else hp["kappa"])
    W = np.array(chain_mod.matrix_from_sparse(snap["weights"], n))
    bonds = np.array(chain_mod.matrix_from_sparse(snap.get("bonds", {}), n))
    stake = np.array(snap["stake"], dtype=np.float64)
    permits = np.array(snap["permits"], dtype=np.float64)

    res = run_epoch(
        W,
        stake,
        permits,
        kappa=kappa,
        bonds=bonds,
        bonds_moving_average=float(hp["bonds_moving_average"]),
        yuma3=bool(hp.get("yuma3", False)),
    )

    out = {"netuid": snap["netuid"], "n": n}
    for name, mine, theirs in (
        ("consensus", res.consensus_u16.astype(np.float64), snap["onchain"].get("consensus")),
        ("incentive", res.incentive_u16.astype(np.float64), snap["onchain"].get("incentive")),
        ("dividend", res.dividend_u16.astype(np.float64), snap["onchain"].get("dividends")),
    ):
        if not theirs:
            out[name] = {"available": False}
            continue
        t = np.array(theirs[:n], dtype=np.float64)
        m = np.array(mine[: len(t)], dtype=np.float64)
        diff = np.abs(m - t)
        same = float(np.mean(diff <= 1.0))
        out[name] = {
            "available": True,
            "exact_share": same,
            "mae_u16": float(diff.mean()),
            "max_u16": float(diff.max()),
            "spearman": _spearman(m, t),
            "nonzero_theirs": int(np.count_nonzero(t)),
            "nonzero_mine": int(np.count_nonzero(m)),
        }
    out["weights_rows"] = int(np.count_nonzero(W.sum(axis=1)))
    out["permitted_validators"] = int(permits.sum())
    out["staked_uids"] = int(np.count_nonzero(stake > 0))
    return out


def verdict(v: dict) -> str:
    shares = [v[k]["exact_share"] for k in ("consensus", "incentive", "dividend")
              if v.get(k, {}).get("available")]
    if not shares:
        return "no on-chain vectors in snapshot"
    worst = min(shares)
    if worst >= 0.98:
        return f"fidelity OK (min exact-share {worst:.1%})"
    if worst >= 0.85:
        return f"fidelity good (min exact-share {worst:.1%})"
    return f"fidelity weak (min exact-share {worst:.1%}) — check stake drift since last epoch"
