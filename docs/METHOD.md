# Method

This document states exactly what `yumabench` computes, where each formula comes from
in the subtensor source, and where it diverges from the chain.

## 1. Inputs of one epoch

`pallets/subtensor/src/epoch/run_epoch.rs` (main branch) builds the epoch from:

| quantity | storage | used for |
|---|---|---|
| `weights[i][j]` | `SubtensorModule.Weights[(netuid,i)]` | validator → miner scores, u16 |
| `stake` | `SubtensorModule.TotalHotkeyAlpha[(hotkey,netuid)]` | stake-weighted consensus, dividends |
| `validator_permit[i]` | `SubtensorModule.ValidatorPermit[netuid]` | which rows count, `active_stake` |
| `kappa` | `SubtensorModule.Kappa[netuid]` | consensus majority (u16, 32767 ≈ 0.5) |
| `bonds_moving_average` | `SubtensorModule.BondsMovingAverage[netuid]` | EMA of bonds (900000 → 0.9) |
| `tempo`, `immunity_period`, `min_allowed_weights`, `max_weight_limit` | same module | scheduling, pruning |

A snapshot stores these plus the chain's stored `Consensus`, `Incentive`, `Dividends`
vectors so `check` can compare.

## 2. The epoch, step by step

1. **Mask and normalise weights.** Self-weights are zeroed (`inplace_mask_diag`), rows of
   non-permitted or inactive validators are zeroed (`inplace_mask_rows`), and each row is
   divided by its sum (`inplace_row_normalize`).
2. **Active stake.** Stake is normalised over uids above the stake threshold and then
   masked to permitted, active validators; only this vector weights consensus and ranks.
3. **Consensus** = `weighted_median_col(active_stake, W, kappa)`
   (`math.rs`): for each miner *j*, the stake-weighted median of the validators' weights,
   where the "majority" parameter means *at most `1 - kappa` of the stake may sit strictly
   above the returned value*. With kappa ≈ 0.5 this is the ordinary stake-weighted median.
4. **Clip** = `min(W[i][j], consensus[j])` (`inplace_col_clip`). Weights *above* consensus
   are pulled down to it; weights *below* are left alone (they are already minority views).
5. **Validator trust** = row sums of the clipped matrix.
6. **Incentive** (miner side) `r_j = Σ_i clipped[i][j] · active_stake[i]`, normalised
   (`matmul(clipped, active_stake)` then `inplace_normalize`).
7. **Bonds** (legacy path) `ΔB = W ∘ S` (each row scaled by its validator's stake), column
   normalised, then `B ← α·ΔB + (1-α)·B` with `α = 1 - bonds_moving_average`.
8. **Dividends** (validator side) `d_i = Σ_j B[i][j] · r_j`, normalised.
   The subtensor call is `matmul_transpose(&ema_bonds, &incentive)`; the name is about the
   vector, the operation is a matrix–vector product, which is why the implementation is
   `ema @ incentive` and not `ema.T @ incentive`. This was the one place where a re-read of
   the chain's output caught a real bug during development (see §5).
9. **Emission.** The two sides are normalised by `sum(incentive) + sum(dividend)`, so the
   non-owner part of the epoch emission is shared in proportion to score mass; the owner
   cut (18% on Bittensor) is taken first.

## 3. Simulation layer (not on chain)

The simulator adds what a *launch* question needs and the chain does not model directly:

* **Quality** `q_j ∈ [0,1]` per miner, and a scoring function per validator
  (`honest`: noisy quality with a floor; `copier`: last epoch's consensus; `lazy`: uniform;
  `ring`: one-hot on an insider).
* **Epoch cost** per miner (`honest` 1.0, `copier` 0.2, `sybil` 0.15) and the registration
  burn (`0.5` TAO by default). ROI = emission / cost; the units are arbitrary but
  *comparable across agents in one run*, which is all the IC question needs.
* **Stake drift**: a validator's stake grows with its dividend, which is the real feedback
  loop that makes consensus copying compound.
* **Mechanisms** transform the miner-side score before normalisation: `topk`, `concave`
  (r^p, p<1), `threshold` (drop shares below τ), `quadratic` (r²). They are applied after
  consensus, so they change payouts without changing the consensus itself — exactly the
  knob a subnet's `Validator` code controls.

## 4. Metrics

| metric | meaning |
|---|---|
| attacker emission share | share of miner emission that goes to miners marked as attackers |
| attacker ROI | attacker emission per unit of attacker cost (0 when there is no attacker) |
| honest ROI | same for honest miners |
| `ic_ok` | honest ROI ≥ attacker ROI (or no attacker present) |
| `copier_stake_advantage` | dividend per unit stake, copiers over honest validators, minus 1 |
| Gini / HHI / top-1 share | concentration of miner emission |
| `validator_attacker_share` | dividend share going to copier/lazy/ring validators |

## 5. Fidelity, measured

`yumabench check` on mainnet subnet 1 (snapshot `examples/snap_1.json`, block 9682253,
last epoch 9682225, 10 permitted validators, 25 staked uids):

| vector | exact share (±1 u16) | mean abs error | max error | Spearman |
|---|---|---|---|---|
| Consensus | 100.0% | 0.012 | 1 | 1.000000 |
| Incentive | 98.4% | 0.13 | 16 | 1.000000 |
| Dividends | 96.5% | 7.3 | 931 | 0.999993 |

The residual error is expected and explainable: the on-chain vectors were computed at the
last epoch block while stake and weights were read 28 blocks later, so a miner that
received a delegation in between moves by a few u16. Consensus, which only changes when a
validator changes its weights, is exact.

## 6. Known gaps

* **Commit-reveal weights** (`CommitRevealWeightsEnabled`) change *when* weights land
  inside a tempo; the engine treats the epoch's weight matrix as given.
* **Liquid alpha / Yuma3** bond path: `run_epoch(..., yuma3=True)` implements the Yuma3
  dividend formula (`Σ_j B̃[i][j]·r_j` times the validator's stake), but the adaptive alpha
  schedule (`compute_liquid_alpha_values`) is not modelled; `check` will show the gap on a
  subnet that has it enabled.
* **Registration/pruning** is priced by a constant burn; the chain's burn rises with the
  number of registered uids (`SubnetMovingPrice`). A scenario can set any burn.
* **Stake threshold** (`get_stake_threshold`) is treated as 0; set it in the snapshot if a
  subnet uses one.

Each of these is a parameter or a small patch, and each is stated rather than hidden —
a designer should know which parts of the number they are trusting.
