"""Unit tests for the epoch engine. Everything here is checkable by hand."""

import numpy as np
import pytest

from yumabench.core import (consensus_vector, emission_split, fixed_to_u16, row_normalize,
                            run_epoch, u16_to_fixed, weighted_median)


def test_weighted_median_uniform_is_median():
    stake = np.array([0.25, 0.25, 0.25, 0.25])
    score = np.array([0.0, 0.4, 0.6, 1.0])
    # minority = 1 - kappa = 0.5, and the chain's comparison is strict (>),
    # so with four equal stakes the answer is the lower of the middle pair.
    assert weighted_median(stake, score, 0.5) == pytest.approx(0.4)


def test_weighted_median_single_validator():
    assert weighted_median(np.array([1.0]), np.array([0.42]), 0.5) == pytest.approx(0.42)


def test_weighted_median_is_robust_to_a_minority():
    # one validator with 20% stake cannot move a median of five
    stake = np.array([0.2, 0.2, 0.2, 0.2, 0.2])
    score = np.array([1.0, 0.1, 0.1, 0.1, 0.1])
    assert weighted_median(stake, score, 0.5) == pytest.approx(0.1)


def test_consensus_single_validator_is_its_row():
    W = np.array([[0.0, 0.3, 0.7]])
    active = np.array([1.0, 0.0, 0.0])
    cons = consensus_vector(W, active, 0.5)
    assert cons[1] == pytest.approx(0.3)
    assert cons[2] == pytest.approx(0.7)


def test_clip_never_raises_a_weight():
    W = np.array([[0.0, 0.9], [0.0, 0.1]])
    permits = np.array([1.0, 1.0])
    stake = np.array([1.0, 1.0])
    res = run_epoch(W, stake, permits, kappa=0.5)
    assert np.all(res.clipped <= W + 1e-12)


def test_incentive_and_dividend_sum_to_one():
    rng = np.random.default_rng(0)
    W = rng.random((5, 12))
    np.fill_diagonal(W[:, :5], 0.0)
    stake = np.array([100, 50, 10, 5, 1] + [0] * 7, dtype=float)
    permits = np.array([1, 1, 1, 1, 1] + [0] * 7, dtype=float)
    res = run_epoch(W, stake, permits, kappa=0.5)
    assert res.incentive.sum() == pytest.approx(1.0, abs=1e-9)
    assert res.dividend.sum() == pytest.approx(1.0, abs=1e-9)


def test_zero_stake_gives_no_emission():
    W = np.zeros((3, 8))
    stake = np.zeros(8)
    permits = np.zeros(8)
    res = run_epoch(W, stake, permits)
    assert res.incentive.sum() == 0.0
    assert res.dividend.sum() == 0.0


def test_better_score_is_never_paid_less():
    rng = np.random.default_rng(3)
    W = rng.random((4, 10))
    np.fill_diagonal(W[:, :4], 0.0)
    stake = np.array([1.0, 1.0, 1.0, 1.0] + [0] * 6)
    permits = np.array([1, 1, 1, 1] + [0] * 6, dtype=float)
    base = run_epoch(W, stake, permits, kappa=0.5).incentive
    W2 = W.copy()
    W2[:, 9] = np.minimum(1.0, W2[:, 9] + 0.2)
    better = run_epoch(W2, stake, permits, kappa=0.5).incentive
    assert better[9] >= base[9] - 1e-9


def test_quantisation_roundtrip():
    x = np.array([0.0, 0.5, 1.0])
    assert np.allclose(u16_to_fixed(fixed_to_u16(x)), x, atol=1e-4)


def test_emission_split_respects_owner_cut():
    inc = np.array([0.5, 0.5, 0.0, 0.0])
    div = np.array([0.0, 0.0, 0.25, 0.25])
    miner, val, owner = emission_split(inc, div, pool=100.0, owner_cut=0.18)
    assert owner == pytest.approx(18.0)
    assert miner.sum() + val.sum() == pytest.approx(82.0)
    # the two sides share the pool by score mass: 1.0 vs 0.5 -> two thirds / one third
    assert miner.sum() == pytest.approx(82.0 * 1.0 / 1.5)


def test_row_normalize_keeps_zero_rows_zero():
    m = np.array([[1.0, 1.0], [0.0, 0.0]])
    out = row_normalize(m)
    assert out[0].tolist() == [0.5, 0.5]
    assert out[1].tolist() == [0.0, 0.0]
