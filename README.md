# yumabench

**Stress-test a Bittensor subnet's incentive mechanism before you burn TAO on it.**

A subnet launch costs registration TAO, an owner cut on every emission, and weeks of
recruiting miners and validators. The part that decides whether any of that survives
contact with reality — *who actually gets paid* — is usually the one thing nobody tests,
because testing it on-chain is slow and expensive and testing it in a spreadsheet means
guessing how Yuma really behaves.

`yumabench` closes that gap:

1. **Freeze a real subnet.** One command pulls the subnet's weights, stake, validator
   permits and hyper-parameters off the Bittensor chain into a small JSON snapshot.
2. **Recompute the epoch offline.** The engine re-implements `pallets/subtensor`'s
   `epoch/run_epoch.rs` + `epoch/math.rs` (stake-weighted median consensus, clipping,
   incentive, bonds EMA, dividends, emission split) in ~400 lines of readable Python.
3. **Check it against the chain.** The recomputed `Consensus`, `Incentive` and
   `Dividends` vectors are scored against the ones the chain actually stored. On
   mainnet subnet 1 this repo reproduces **100.0% / 98.4% / 96.5%** of the entries
   within ±1 u16, with mean absolute error of 0.01 / 0.13 / 7.3 u16.
4. **Attack it.** Six adversarial populations (copier miners, Sybil farms, collusion
   rings, consensus-copying validators, lazy validators, stake capture) run over
   many epochs with registration economics, and report who out-earns whom.
5. **Change the rule and re-run.** Four miner-side reward transforms (top-k, concave,
   threshold, quadratic) are compared under the same adversary.

Everything runs offline, in a second, on a laptop. No chain, no wallet, no TAO.

```
pip install -e .
python -m yumabench.cli fetch   --netuid 1 --out examples/snap_1.json   # ~3 min, needs RPC
python -m yumabench.cli check   --snapshot examples/snap_1.json
python -m yumabench.cli matrix
python -m yumabench.cli compare --scenario copier_miner
python -m yumabench.cli report  --snapshot examples/snap_1.json --out reports/report.html
```

## What it finds

From the bundled scenarios (30 epochs, kappa 0.5, bonds moving average 0.9, owner cut 18%):

| scenario | what the adversary does | result |
|---|---|---|
| `consensus_copying` | validators republish last epoch's consensus instead of evaluating | copier earns **+25.7% dividend per unit stake** vs an honest validator, and the gap **grows** every epoch as its bonds accumulate |
| `collusion_ring` | three validators with >1-kappa stake push one mediocre miner | insider takes **100%** of miner emission; honest validators' weights are clipped down to the ring's number |
| `stake_capture` | one whale holds more than 1-kappa of active stake | same capture with a single key: **100%** of miner emission |
| `copier_miner` | miners resubmit the best miner's answer | copier earns **6× the emission per unit cost** of an honest miner at 24.5% of the pool |
| `sybil_farm` | 30 cheap registrations, low-quality work | **0%** of emission *if* validators keep a quality floor; with lazy/uniform weights Sybil emission dilutes honest miners |

Mechanism comparison under the `copier_miner` adversary:

| mechanism | attacker share | Gini | note |
|---|---|---|---|
| `yuma` (chain default) | 24.5% | 0.192 | rewards observed quality, so a copier is paid as an innovator |
| `concave` (p=0.5) | 20.6% | 0.109 | flattens the tail, best fairness of the four |
| `threshold` (2%) | 37.0% | 0.521 | **worse**: the copier clears the bar and honest mid-tier miners do not |
| `topk` (25%) | 59.6% | 0.721 | **worst**: top-k pays *observed* score, and a copier's observed score is the best miner's |

The point of the last two rows is the one a spreadsheet cannot give you: mechanisms that
look like they punish free-riders can reward them, because the subnet cannot observe
effort — only output.

## Why this is a tool and not a notebook

* **Fidelity is measured, not asserted.** `check` prints exact-share, mean/max error and
  Spearman correlation against the chain for three vectors, and the test suite fails if
  fidelity drops below 90%.
* **Every attack is a readable object.** `yumabench/scenarios.py` is 120 lines; the
  adversary is a `Miner`/`Validator` with a `kind`, so a subnet team can add their own.
* **Reproducible.** Fixed seeds, JSON output per run, HTML report with the same numbers.
* **No chain dependency for experiments.** Snapshots are portable; the simulator never
  touches the network.

## What it does not do

* It does not model commit-reveal timing, liquid alpha, or the exact Yuma3 bond path
  bit-for-bit; `core.run_epoch(..., yuma3=True)` implements the Yuma3 dividend formula,
  and the `check` comparison reports what the difference costs. Those are the next two
  items on the roadmap and are stated in `docs/METHOD.md`.
* It does not decide your mechanism for you. It gives the numbers; the design call is
  the subnet team's.
* It is not a fork of `bittensor`. It is a second implementation, deliberately, so the
  two can be diffed.

## Layout

```
yumabench/core.py        epoch engine (consensus, clipping, incentive, bonds, dividends)
yumabench/chain.py       live snapshot importer + JSON schema
yumabench/validate.py    fidelity check against on-chain vectors
yumabench/sim.py         multi-epoch simulator, mechanisms, metrics
yumabench/scenarios.py   the six adversary populations
yumabench/report.py      self-contained HTML report
yumabench/cli.py         fetch / check / run / matrix / compare / report
tests/                   19 tests, all offline
docs/METHOD.md           formulas, source references, limitations
docs/PITCH.md            what it is for and who pays for it
reports/                 generated report + JSON data
```

## Demo

A 70-second walkthrough: <https://youtu.be/q-7UIHhEMY0>

## Built for the 2026 Bittensor Global Hackathon (Track 2: Developer Tools & Infrastructure)

New code written during the hackathon window (27 Nov 2026 – 12 Jan 2027); no prior
awarded project is reused. MIT licensed.
