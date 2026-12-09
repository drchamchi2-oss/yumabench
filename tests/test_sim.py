"""Tests for the simulator, the attack scenarios and the mainnet snapshot."""

import os

import numpy as np
import pytest

from yumabench import chain, scenarios, sim, validate

SNAP = os.path.join(os.path.dirname(__file__), "..", "examples", "snap_1.json")


def test_all_scenarios_run_and_are_deterministic():
    for name, factory in scenarios.ALL.items():
        a = sim.run(factory())
        b = sim.run(factory())
        assert a["summary"] == b["summary"], name
        assert len(a["history"]) == 30


def test_consensus_copying_pays_a_copier_more_per_stake():
    out = sim.run(scenarios.consensus_copying())
    assert out["summary"]["copier_stake_advantage"] > 0.05


def test_collusion_ring_takes_the_miner_pool():
    out = sim.run(scenarios.collusion_ring())
    assert out["summary"]["final_attacker_share"] > 0.9


def test_sybil_farm_earns_nothing_under_a_quality_floor():
    out = sim.run(scenarios.sybil_farm())
    assert out["summary"]["final_attacker_share"] < 0.01


def test_copier_miner_out_earns_honest_per_cost():
    out = sim.run(scenarios.copier_miner())
    s = out["summary"]
    assert s["attacker_roi"] > s["honest_roi"]
    assert s["ic_ok"] is False


def test_concave_reduces_concentration_vs_topk():
    scn = scenarios.copier_miner()
    rows = {r["mechanism"]: r for r in sim.compare(scn)}
    assert rows["concave"]["final_gini"] < rows["topk"]["final_gini"]


@pytest.mark.skipif(not os.path.exists(SNAP), reason="no snapshot bundled")
def test_snapshot_reproduces_onchain_vectors():
    snap = chain.load(SNAP)
    v = validate.validate(snap)
    assert v["consensus"]["exact_share"] > 0.9
    assert v["incentive"]["exact_share"] > 0.9
    assert v["dividend"]["exact_share"] > 0.9


@pytest.mark.skipif(not os.path.exists(SNAP), reason="no snapshot bundled")
def test_snapshot_sparse_matrix_shapes():
    snap = chain.load(SNAP)
    m = chain.matrix_from_sparse(snap["weights"], snap["n"])
    assert len(m) == snap["n"]
    assert np.array(m).shape == (snap["n"], snap["n"])
