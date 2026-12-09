"""
yumabench.core — a faithful, offline re-implementation of Substrate/Bittensor's
epoch consensus (Yuma) used by `pallets/subtensor/src/epoch/run_epoch.rs` and
`pallets/subtensor/src/epoch/math.rs`.

Every function here mirrors a specific function in the subtensor source; the
docstrings carry the reference.  The point of the package is to let a subnet
designer replay real subnet state *without a chain* and then attack it.

Values follow the chain's fixed-point representation: weights and stored
consensus/incentive/dividend vectors are u16 in [0, 65535] with 65535 == 1.0.
We compute in float64 and quantise only when mirroring stored values.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

U16 = 65535.0


# --------------------------------------------------------------------------
# fixed point helpers (math.rs: fixed_proportion_to_u16 / u16_proportion_to_fixed)
# --------------------------------------------------------------------------

def u16_to_fixed(x) -> np.ndarray:
    return np.asarray(x, dtype=np.float64) / U16


def fixed_to_u16(x) -> np.ndarray:
    return np.clip(np.rint(np.asarray(x, dtype=np.float64) * U16), 0, U16).astype(np.uint16)


def inplace_normalize(v: np.ndarray) -> np.ndarray:
    """math.rs: inplace_normalize — divide by the sum, zeros stay zeros."""
    s = float(np.sum(v))
    if s == 0.0:
        return np.zeros_like(v)
    return v / s


def row_normalize(m: np.ndarray) -> np.ndarray:
    """math.rs: inplace_row_normalize — per-validator normalisation of weights."""
    out = np.zeros_like(m)
    for i in range(m.shape[0]):
        s = float(np.sum(m[i]))
        if s > 0.0:
            out[i] = m[i] / s
    return out


def col_clip(m: np.ndarray, threshold: np.ndarray) -> np.ndarray:
    """math.rs: inplace_col_clip — value = min(value, consensus column)."""
    return np.minimum(m, threshold.reshape(1, -1))


# --------------------------------------------------------------------------
# stake-weighted median (math.rs: weighted_median / weighted_median_col)
# --------------------------------------------------------------------------

def weighted_median(stake: np.ndarray, score: np.ndarray, minority: float) -> float:
    """Stake-weighted median with the chain's "minority from the top" semantics.

    Returns the score value `p` such that the stake strictly above `p` is at most
    `minority` while the stake above-or-at `p` is more than `minority`, i.e. the
    (1 - minority) stake quantile measured from the bottom.  With the chain's
    kappa (~0.5) this is the ordinary stake-weighted median.
    """
    if len(stake) == 0:
        return 0.0
    order = np.argsort(-score, kind="stable")
    s = score[order]
    w = stake[order]
    cum = 0.0
    i = 0
    n = len(s)
    while i < n:
        j = i
        group = 0.0
        while j < n and s[j] == s[i]:
            group += float(w[j])
            j += 1
        if cum + group > minority:
            return float(s[i])
        cum += group
        i = j
    return 0.0


def consensus_vector(weights: np.ndarray, active_stake: np.ndarray, kappa: float) -> np.ndarray:
    """math.rs: weighted_median_col(active_stake, weights, kappa).

    `weights` is validators x uids (already row-normalised, diagonal masked).
    Only validators with positive active stake take part, as on chain.
    """
    n_rows, n_cols = weights.shape
    stakes = active_stake[active_stake > 0.0]
    if stakes.size == 0:
        return np.zeros(n_cols)
    stake_norm = stakes / stakes.sum()
    minority = 1.0 - kappa
    consensus = np.zeros(n_cols)
    rows = np.where(active_stake > 0.0)[0]
    for c in range(n_cols):
        consensus[c] = weighted_median(stake_norm, weights[rows, c], minority)
    return consensus


# --------------------------------------------------------------------------
# the epoch
# --------------------------------------------------------------------------

@dataclass
class EpochTerms:
    consensus: np.ndarray          # per uid
    clipped: np.ndarray            # validators x uids
    incentive: np.ndarray          # per uid, sums to 1 (miner side)
    dividend: np.ndarray           # per uid, sums to 1 (validator side)
    validator_trust: np.ndarray    # per validator
    bonds: np.ndarray              # validators x uids (EMA update)
    incentive_u16: np.ndarray = field(default=None)   # quantised, as stored
    dividend_u16: np.ndarray = field(default=None)
    consensus_u16: np.ndarray = field(default=None)


def run_epoch(
    weights: np.ndarray,
    stake: np.ndarray,
    permits: np.ndarray,
    kappa: float = 0.5,
    bonds: np.ndarray | None = None,
    bonds_moving_average: float = 0.9,
    yuma3: bool = False,
    mechanism=None,
) -> EpochTerms:
    """One epoch of Yuma, following run_epoch.rs step by step.

    weights  : validators x uids raw weights in [0, 1] (u16/65535 already applied
               by the caller); entries for deregistered uids must already be 0.
    stake    : per uid (validators hold stake too; miners' stake only matters for
               validator rows, exactly as on chain).
    permits  : per uid validator permit (bool).
    bonds    : previous bonds matrix (validators x uids) or None for a cold epoch.
    mechanism: optional callable (clipped, stake, incentive) -> incentive used to
               let designers test alternative miner-side reward transforms.
    """
    n = weights.shape[1]
    nv = weights.shape[0]
    if weights.shape != (nv, n):
        raise ValueError("weights must be validators x uids")

    w = np.array(weights, dtype=np.float64, copy=True)
    # inplace_mask_diag: a validator cannot weight itself
    np.fill_diagonal(w[:, :nv], 0.0)
    # inplace_mask_rows: only permitted validators set weights
    permit_rows = np.zeros(n)
    permit_rows[: min(n, len(permits))] = np.asarray(permits, dtype=np.float64)[: min(n, len(permits))]
    permit_cols = np.zeros(nv)          # row i is uid i
    permit_cols[: min(nv, n)] = permit_rows[: min(nv, n)]
    w[permit_cols == 0.0, :] = 0.0
    w = row_normalize(w)

    # active stake is stake on permitted, staked uids (run_epoch uses active_stake)
    active = np.asarray(stake, dtype=np.float64)
    active_stake = active * (np.arange(n) < len(permits))
    active_stake[permit_rows == 0.0] = 0.0

    val_stake = active_stake[:nv]          # stake that belongs to validators (rows)
    consensus = consensus_vector(w, val_stake, kappa)
    clipped = col_clip(w, consensus)
    validator_trust = clipped.sum(axis=1)

    ranks = inplace_normalize(clipped.T @ val_stake)  # r_j = SUM_i w_ij * s_i
    incentive = ranks.copy()
    if mechanism is not None:
        incentive = inplace_normalize(np.asarray(mechanism(clipped, active_stake, ranks), dtype=np.float64))

    # bonds / dividends
    if bonds is None:
        bonds = np.zeros_like(w)
    if yuma3:
        # compute_bonds (Yuma3): EMA of weights_for_bonds against stored bonds,
        # then column normalise and weight by the validator's own stake.
        alpha = 1.0 - bonds_moving_average
        ema = alpha * w + (1.0 - alpha) * bonds
        ema_norm = ema.copy()
        for j in range(n):
            s = float(np.sum(ema_norm[:, j]))
            if s > 0.0:
                ema_norm[:, j] = ema_norm[:, j] / s
        total_bonds = (ema_norm @ incentive).sum(axis=1) * val_stake
        dividend = inplace_normalize(total_bonds)
        bonds_out = ema
    else:
        # legacy path (run_epoch.rs, "original Yuma")
        # math.rs: row_hadamard(W, S) scales each row (validator) by its own stake
        b_delta = w * val_stake.reshape(-1, 1)
        for j in range(n):
            s = float(np.sum(b_delta[:, j]))
            if s > 0.0:
                b_delta[:, j] = b_delta[:, j] / s
        alpha = 1.0 - bonds_moving_average
        ema = alpha * b_delta + (1.0 - alpha) * bonds
        for j in range(n):
            s = float(np.sum(ema[:, j]))
            if s > 0.0:
                ema[:, j] = ema[:, j] / s
        # math.rs: matmul_transpose(B, I) = B @ I  -> dividends are per validator
        dividend = inplace_normalize(ema @ incentive)
        bonds_out = ema

    return EpochTerms(
        consensus=consensus,
        clipped=clipped,
        incentive=incentive,
        dividend=dividend,
        validator_trust=validator_trust,
        bonds=bonds_out,
        incentive_u16=fixed_to_u16(incentive),
        dividend_u16=fixed_to_u16(dividend),
        consensus_u16=fixed_to_u16(consensus),
    )


def emission_split(incentive, dividend, pool: float, owner_cut: float = 0.18):
    """Split an epoch's alpha emission the way run_epoch does.

    run_epoch normalises incentive and dividend by (sum incentive + sum dividend)
    so that the two sides share the non-owner part of the emission in proportion
    to their combined score mass.
    """
    inc = np.asarray(incentive, dtype=np.float64)
    div = np.asarray(dividend, dtype=np.float64)
    total = inc.sum() + div.sum()
    owner = pool * owner_cut
    rest = pool - owner
    if total <= 0.0:
        return np.zeros_like(inc), np.zeros_like(div), owner
    return rest * inc / total, rest * div / total, owner
